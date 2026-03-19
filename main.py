#!/usr/bin/env python3
import asyncio
import argparse
import logging
import os
from dotenv import load_dotenv
from rich.console import Console
from rich.prompt import Confirm

from config_loader import load_config, ConfigError
from db import AuditDB
from ingester.polymarket import PolymarketIngester
from ingester.manifold import ManifoldIngester
from ingester.kalshi import KalshiIngester
from ingester.metaculus import MetaculusIngester
from ingester.ingester import DataIngester
from signal_engine.engine import SignalEngine
from arb_scanner.scanner import ArbScanner
from decision.engine import DecisionEngine
from execution.position_store import PositionStore
from execution.engine import ExecutionEngine
from models import Order

import yaml

console = Console()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def load_watchlist(path: str = "watchlist.yaml") -> tuple[list[dict], list[dict]]:
    with open(path) as f:
        data = yaml.safe_load(f)
    return data.get("markets", []), data.get("implications", [])


def check_env() -> None:
    required = [
        "POLYMARKET_API_KEY", "POLYMARKET_API_SECRET", "POLYMARKET_PASSPHRASE",
        "KALSHI_API_KEY", "KALSHI_API_SECRET",
    ]
    missing = [k for k in required if not os.getenv(k)]
    if missing:
        raise SystemExit(f"Missing required environment variables: {', '.join(missing)}")


async def approval_loop(
    approval_queue: asyncio.Queue,
    order_queue: asyncio.Queue,
    db: AuditDB,
    timeout: float,
) -> None:
    while True:
        order: Order = await approval_queue.get()
        opp = order.opportunity
        console.print(f"\n[bold yellow]APPROVAL REQUIRED[/bold yellow]")
        console.print(f"  Market: {opp.market_id}")
        console.print(f"  Side: {opp.side}  |  Price: {opp.polymarket_price:.3f}")
        console.print(f"  Fair Value: {opp.fair_value:.3f}  |  Edge: {opp.edge:.3f}")
        console.print(f"  Confidence: {opp.confidence:.2f}  |  Size: ${opp.position_size_usdc:.2f}")
        console.print(f"  Sources: {', '.join(opp.sources)}")

        try:
            approved = await asyncio.wait_for(
                asyncio.get_event_loop().run_in_executor(
                    None, lambda: Confirm.ask("Execute this trade?")
                ),
                timeout=timeout,
            )
        except asyncio.TimeoutError:
            order.status = "expired"
            await db.log_order(order, fill_price=None, realized_pnl=None)
            console.print("[dim]Approval timed out — opportunity expired.[/dim]")
            continue

        if approved:
            order.status = "approved"
            await order_queue.put(order)
        else:
            order.status = "rejected"
            await db.log_order(order, fill_price=None, realized_pnl=None)


async def execution_loop(
    order_queue: asyncio.Queue,
    execution_engine: ExecutionEngine,
    position_store: PositionStore,
    db: AuditDB,
) -> None:
    while True:
        order: Order = await order_queue.get()
        try:
            result = await execution_engine.submit_order(order)
            fill_price = result.get("price", order.opportunity.polymarket_price)
            order.status = "filled"
            await position_store.open_position(order, entry_price=fill_price)
            await db.log_order(order, fill_price=fill_price, realized_pnl=None)
            console.print(
                f"[green]Order filled[/green]: {order.opportunity.market_id} "
                f"{order.opportunity.side} @ {fill_price:.3f} "
                f"(${order.opportunity.position_size_usdc:.2f})"
            )
        except Exception as e:
            order.status = "rejected"
            await db.log_order(order, fill_price=None, realized_pnl=None)
            logger.error(f"Order submission failed: {e}")


async def pipeline_loop(
    raw_queue: asyncio.Queue,
    opportunity_queue: asyncio.Queue,
    signal_engine: SignalEngine,
    arb_scanner: ArbScanner,
    watchlist: list[dict],
    implications: list[dict],
    impl_arb_min_edge: float,
    expiry_arb_cfg: dict,
    db: AuditDB,
    data_ttl: float,
) -> None:
    from datetime import datetime, timezone
    snapshots: dict = {}
    source_probs: dict = {}

    while True:
        msg_type, data = await raw_queue.get()

        if msg_type == "polymarket_snapshot":
            snapshots[data.market_id] = data
        elif msg_type == "source_probability":
            source_probs.setdefault(data.market_id, []).append(data)

        for market_id, snap in list(snapshots.items()):
            if (datetime.now(timezone.utc) - snap.timestamp).total_seconds() > data_ttl:
                continue
            probs = source_probs.get(market_id, [])
            opp = signal_engine.evaluate(snap, probs)
            if opp:
                await db.log_opportunity(opp, action="queued")
                await opportunity_queue.put(opp)
            arb_opps = arb_scanner.scan_cross_market(snap, probs)
            for arb_opp in arb_opps:
                await db.log_opportunity(arb_opp, action="queued")
                await opportunity_queue.put(arb_opp)

            # Expiry arb: buy both YES + NO when their ask sum < $1 near settlement
            expiry_opps = arb_scanner.scan_expiry_arb(
                snap,
                max_minutes_to_expiry=expiry_arb_cfg.get("max_minutes_to_expiry", 5.0),
                min_profit_per_dollar=expiry_arb_cfg.get("min_profit_per_dollar", 0.02),
            )
            for opp in expiry_opps:
                await db.log_opportunity(opp, action="queued")
                await opportunity_queue.put(opp)

        # Implication arb scan runs across all live snapshots each cycle.
        if implications:
            impl_opps = arb_scanner.scan_implication_markets(
                snapshots, implications, min_abs_edge=impl_arb_min_edge,
            )
            for opp in impl_opps:
                await db.log_opportunity(opp, action="queued")
                await opportunity_queue.put(opp)


async def decision_loop(
    opportunity_queue: asyncio.Queue,
    order_queue: asyncio.Queue,
    approval_queue: asyncio.Queue,
    decision_engine: DecisionEngine,
    position_store: PositionStore,
    db: AuditDB,
) -> None:
    while True:
        opp = await opportunity_queue.get()
        decision_engine.current_exposure = await position_store.total_open_exposure()
        await decision_engine.route(opp, order_queue=order_queue, approval_queue=approval_queue)


async def exit_monitor_loop(
    position_store: PositionStore,
    execution_engine: ExecutionEngine,
    snapshots: dict,
    db: AuditDB,
    interval: float = 30.0,
) -> None:
    while True:
        await asyncio.sleep(interval)
        positions = await position_store.get_open_positions()
        for pos in positions:
            snap = snapshots.get(pos["market_id"])
            if not snap:
                continue
            reason = execution_engine.check_exit_condition(pos, snap)
            if reason:
                exit_price = snap.no_price if pos["side"] == "NO" else snap.yes_price
                await position_store.close_position(
                    pos["id"], exit_price=exit_price, exit_reason=reason
                )
                logger.info(f"Closed position {pos['id']} ({pos['market_id']}) — {reason}")


async def run_bot(cfg: dict, watchlist: list[dict], implications: list[dict]) -> None:
    load_dotenv()
    check_env()

    db = AuditDB("audit.db")
    await db.init()

    position_store = PositionStore("positions.db")
    await position_store.init()

    poly_ingester = PolymarketIngester(
        api_key=os.environ["POLYMARKET_API_KEY"],
        api_secret=os.environ["POLYMARKET_API_SECRET"],
        passphrase=os.environ["POLYMARKET_PASSPHRASE"],
    )
    kalshi_ingester = KalshiIngester(
        api_key=os.environ["KALSHI_API_KEY"],
        api_secret=os.environ["KALSHI_API_SECRET"],
    )
    manifold_ingester = ManifoldIngester()
    metaculus_ingester = MetaculusIngester()

    raw_queue: asyncio.Queue = asyncio.Queue(maxsize=500)
    opportunity_queue: asyncio.Queue = asyncio.Queue(maxsize=200)
    order_queue: asyncio.Queue = asyncio.Queue(maxsize=50)
    approval_queue: asyncio.Queue = asyncio.Queue(maxsize=50)

    signal_engine = SignalEngine(
        source_weights=cfg["source_weights"],
        min_edge_threshold=cfg["execution"]["min_edge_threshold"],
    )
    arb_scanner = ArbScanner(arb_config=cfg["arb"])

    bankroll = cfg.get("bankroll_usdc", 500.0)
    decision_engine = DecisionEngine(
        exec_config=cfg["execution"],
        kelly_config=cfg["kelly"],
        bankroll=bankroll,
    )
    execution_engine = ExecutionEngine(
        api_key=os.environ["POLYMARKET_API_KEY"],
        api_secret=os.environ["POLYMARKET_API_SECRET"],
        passphrase=os.environ["POLYMARKET_PASSPHRASE"],
        position_store=position_store,
        exit_config=cfg["exit"],
    )
    data_ingester = DataIngester(
        polymarket_ingester=poly_ingester,
        manifold_ingester=manifold_ingester,
        kalshi_ingester=kalshi_ingester,
        metaculus_ingester=metaculus_ingester,
        watchlist=watchlist,
        polling_config=cfg["polling"],
        raw_queue=raw_queue,
    )

    snapshots: dict = {}

    console.print("[bold green]Polymarket Trade Bot starting...[/bold green]")

    impl_arb_cfg = cfg.get("implication_arb", {})
    impl_arb_min_edge = impl_arb_cfg.get("min_abs_edge", 0.05)
    expiry_arb_cfg = cfg.get("expiry_arb", {})

    await asyncio.gather(
        data_ingester.run(),
        pipeline_loop(raw_queue, opportunity_queue, signal_engine, arb_scanner,
                      watchlist, implications, impl_arb_min_edge, expiry_arb_cfg,
                      db, cfg["polling"]["data_ttl_seconds"]),
        decision_loop(opportunity_queue, order_queue, approval_queue,
                      decision_engine, position_store, db),
        approval_loop(approval_queue, order_queue, db,
                      timeout=cfg["execution"]["approval_timeout_seconds"]),
        execution_loop(order_queue, execution_engine, position_store, db),
        exit_monitor_loop(position_store, execution_engine, snapshots, db),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Polymarket Trade Bot")
    parser.add_argument("--config", default="config.yaml", help="Path to config file")
    parser.add_argument("--watchlist", default="watchlist.yaml", help="Path to watchlist file")
    parser.add_argument("--backtest", metavar="DATA_DIR",
                        help="Run backtest on CSV data in DATA_DIR instead of live trading")
    args = parser.parse_args()

    try:
        cfg = load_config(args.config)
    except ConfigError as e:
        raise SystemExit(f"Config error: {e}")

    watchlist, implications = load_watchlist(args.watchlist)

    if args.backtest:
        from backtest import run_backtest
        asyncio.run(run_backtest(cfg, watchlist, data_dir=args.backtest))
    else:
        asyncio.run(run_bot(cfg, watchlist, implications))


if __name__ == "__main__":
    main()
