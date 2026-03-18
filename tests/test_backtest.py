import pytest
import csv
import json
import os
from pathlib import Path
from backtest import run_backtest


MINIMAL_CONFIG = {
    "execution": {
        "auto_execute_confidence_threshold": 0.75,
        "auto_execute_max_size_usdc": 50.0,
        "max_single_position_usdc": 200.0,
        "max_total_exposure_usdc": 1000.0,
        "min_edge_threshold": 0.03,
        "approval_timeout_seconds": 120,
    },
    "kelly": {"max_fraction": 0.25},
    "exit": {"profit_threshold": 0.80, "stop_loss_pct": 0.50},
    "arb": {"polymarket_fee_rate": 0.02, "kalshi_fee_rate": 0.015, "manifold_fee_rate": 0.00},
    "source_weights": {"manifold": 0.25, "kalshi": 0.30, "metaculus": 0.25, "polymarket_momentum": 0.20},
    "polling": {"data_ttl_seconds": 120},
}

WATCHLIST = [{"polymarket_id": "m1", "question": "Will X happen?"}]


@pytest.mark.asyncio
async def test_backtest_produces_report(tmp_path):
    # Write minimal market CSV
    market_csv = tmp_path / "m1.csv"
    with open(market_csv, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["timestamp", "yes_bid", "yes_ask", "no_bid", "no_ask", "volume_24h"])
        writer.writerow(["2025-01-01T00:00:00Z", "0.38", "0.42", "0.58", "0.62", "15000"])
        writer.writerow(["2025-01-01T00:00:30Z", "0.39", "0.43", "0.57", "0.61", "15000"])

    # Write external signals CSV
    signals_csv = tmp_path / "external_signals.csv"
    with open(signals_csv, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["timestamp", "market_id", "source", "yes_probability"])
        writer.writerow(["2025-01-01T00:00:00Z", "m1", "manifold", "0.55"])
        writer.writerow(["2025-01-01T00:00:00Z", "m1", "kalshi", "0.56"])
        writer.writerow(["2025-01-01T00:00:00Z", "m1", "metaculus", "0.54"])

    report = await run_backtest(MINIMAL_CONFIG, WATCHLIST, data_dir=str(tmp_path))
    assert "total_return" in report
    assert "win_rate" in report
    assert "trades" in report
