import csv
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from models import PolymarketSnapshot, SourceProbability
from signal_engine.engine import SignalEngine
from arb_scanner.scanner import ArbScanner
from decision.kelly import kelly_size


def load_market_csv(path: str, market_id: str) -> list[PolymarketSnapshot]:
    snaps = []
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            ts = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
            yes_bid = float(row["yes_bid"])
            yes_ask = float(row["yes_ask"])
            no_bid = float(row["no_bid"])
            no_ask = float(row["no_ask"])
            snaps.append(PolymarketSnapshot(
                market_id=market_id, question="",
                yes_bid=yes_bid, yes_ask=yes_ask,
                no_bid=no_bid, no_ask=no_ask,
                yes_price=(yes_bid + yes_ask) / 2,
                no_price=(no_bid + no_ask) / 2,
                volume_24h=float(row["volume_24h"]),
                timestamp=ts,
            ))
    return snaps


def load_signals_csv(path: str) -> dict[str, list[SourceProbability]]:
    """Returns {market_id: [SourceProbability]}"""
    signals: dict = {}
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            mid = row["market_id"]
            sp = SourceProbability(
                market_id=mid, source=row["source"],
                yes_probability=float(row["yes_probability"]),
                timestamp=datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00")),
            )
            signals.setdefault(mid, []).append(sp)
    return signals


async def run_backtest(cfg: dict, watchlist: list[dict], data_dir: str) -> dict:
    signal_engine = SignalEngine(
        source_weights=cfg["source_weights"],
        min_edge_threshold=cfg["execution"]["min_edge_threshold"],
    )
    arb_scanner = ArbScanner(arb_config=cfg["arb"])

    signals_path = os.path.join(data_dir, "external_signals.csv")
    all_signals = load_signals_csv(signals_path) if os.path.exists(signals_path) else {}

    trades = []
    bankroll = 500.0

    for market in watchlist:
        mid = market["polymarket_id"]
        csv_path = os.path.join(data_dir, f"{mid}.csv")
        if not os.path.exists(csv_path):
            continue

        snapshots = load_market_csv(csv_path, mid)
        probs = all_signals.get(mid, [])

        for snap in snapshots:
            opp = signal_engine.evaluate(snap, probs)
            if opp:
                _, size = kelly_size(
                    polymarket_price=opp.polymarket_price,
                    fair_value=opp.fair_value,
                    bankroll=bankroll,
                    max_fraction=cfg["kelly"]["max_fraction"],
                    max_position=cfg["execution"]["max_single_position_usdc"],
                )
                if size > 0:
                    trades.append({
                        "market_id": mid,
                        "timestamp": snap.timestamp.isoformat(),
                        "side": opp.side,
                        "entry_price": opp.polymarket_price,
                        "fair_value": opp.fair_value,
                        "edge": opp.edge,
                        "size_usdc": size,
                        "type": opp.type,
                    })

    total_invested = sum(t["size_usdc"] for t in trades)
    total_expected_return = sum(t["size_usdc"] * t["edge"] for t in trades)
    win_rate = len([t for t in trades if t["edge"] > 0]) / len(trades) if trades else 0.0

    report = {
        "total_trades": len(trades),
        "total_invested_usdc": round(total_invested, 2),
        "total_expected_return_usdc": round(total_expected_return, 2),
        "total_return": round(total_expected_return / total_invested, 4) if total_invested else 0.0,
        "win_rate": round(win_rate, 4),
        "trades": trades,
    }

    report_path = os.path.join(data_dir, "backtest_report.json")
    print(json.dumps(report, indent=2))
    with open(report_path, "w") as f:
        json.dump(report, f, indent=2)
    print(f"\nReport saved to {report_path}")

    return report
