# SIBYL

```
                    ░░░░░░░░░░░░
                ░░░░▒▒▒▒▒▒▒▒▒▒▒▒░░░░
             ░░░▒▒▒▒▓▓▓▓▓▓▓▓▓▓▓▓▒▒▒▒░░░
           ░░▒▒▒▓▓▓▓▓▓▒▒▒▒▒▒▒▒▓▓▓▓▓▓▒▒▒░░
          ░▒▒▓▓▓▓▒▒▒░░░░░▒▒░░░░░▒▒▒▓▓▓▓▒▒░
         ░▒▒▓▓▒▒░░░░░░░▒▒▒▒▒▒░░░░░░░▒▒▓▓▒▒░
        ░▒▒▓▓▒░░░░░░▒▒▒▓▓▓▓▓▓▒▒▒░░░░░░▒▓▓▒▒░
        ░▒▓▓▒░░░░▒▒▒▓▓▓████████▓▓▓▒▒░░░░▒▓▓▒░
        ░▒▓▓░░░░▒▒▓▓▓██▓▓▓▓▓▓▓▓██▓▓▒▒░░░░▓▓▒░
        ░▒▓▓░░░▒▒▓▓██▓░░░░░░░░░░▓██▓▒▒░░░▓▓▒░
        ░▒▓▓░░░▒▒▓▓██░░░▒▒████▒░░██▓▒▒░░░▓▓▒░
        ░▒▓▓░░░▒▒▓▓██░░▒▒██████▒░██▓▒▒░░░▓▓▒░
        ░▒▓▓░░░▒▒▓▓██░░░▒▒████▒░░██▓▒▒░░░▓▓▒░
        ░▒▓▓░░░▒▒▓▓██▓░░░░░░░░░░▓██▓▒▒░░░▓▓▒░
        ░▒▓▓░░░░▒▒▓▓▓██▓▓▓▓▓▓▓▓██▓▓▒▒░░░░▓▓▒░
        ░▒▓▓▒░░░░▒▒▓▓▓████████▓▓▓▒▒░░░░▒▓▓▒░
        ░▒▒▓▓▒░░░░▒▒▒▓▓▓▓▓▓▓▓▒▒▒░░░░░▒▓▓▒▒░
         ░▒▒▓▓▒▒░░░░░░░▒▒▒▒▒░░░░░░░▒▒▓▓▒▒░
           ░▒▒▒▓▓▓▓▒▒▒▒▒▒▒▒▒▒▒▒▒▒▓▓▓▓▒▒▒░
             ░░░▒▒▒▒▓▓▓▓▓▓▓▓▓▓▓▓▒▒▒▒░░░
                ░░░░▒▒▒▒▒▒▒▒▒▒▒▒░░░░
                    ░░░░░░░░░░░░

   ███████╗██╗██████╗ ██╗   ██╗██╗
   ██╔════╝██║██╔══██╗╚██╗ ██╔╝██║
   ███████╗██║██████╔╝ ╚████╔╝ ██║
   ╚════██║██║██╔══██╗  ╚██╔╝  ██║
   ███████║██║██████╔╝   ██║   ███████╗
   ╚══════╝╚═╝╚═════╝    ╚═╝   ╚══════╝

         Signal. Predict. Execute.
```

> *The sibyls were the oracles of the ancient world — consulted by those who needed to know what the future held. SIBYL does the same for prediction markets.*

A local Python bot that trades on [Polymarket](https://polymarket.com) by combining signal-based trading with cross-market arbitrage. It auto-executes high-confidence small trades and routes larger or uncertain trades to a human approval queue.

---

## Why SIBYL, not a Telegram bot?

Telegram trading bots are everywhere. Most of them are dangerous. SIBYL was built from the ground up to fix every major risk they carry.

| | Telegram bots | SIBYL |
|---|---|---|
| **Where your API keys live** | On a stranger's server | Only on your own machine |
| **Who can trigger trades** | Anyone with bot access, plus the bot operator | Only you |
| **Transparency** | Closed source — you cannot see what it does | Fully open source — read every line |
| **Risk controls** | None, or cosmetic | Hard limits enforced in code: per-trade cap, total exposure cap, Kelly fraction cap, stop-loss |
| **Human oversight** | Fully autonomous, no approval step | Low-confidence or large trades require your explicit approval before execution |
| **Audit trail** | None | Every opportunity, order, and decision logged locally to SQLite |
| **Data if bot goes offline** | Gone | Yours, local, always |
| **Subscription / cut of profits** | Often yes | None — self-hosted, zero fees |

### The specific risks Telegram bots carry

**Key theft.** When you hand your API keys to a Telegram bot, those keys live on infrastructure you do not control. A single breach, an operator exit-scam, or a misconfigured server exposes your exchange account to anyone. SIBYL never sends your keys anywhere — they are read from a local `.env` file and used only to talk directly to Polymarket and Kalshi.

**Blind execution.** Most Telegram bots fire orders the moment a signal triggers, with no size limits and no way to review a trade before it executes. SIBYL enforces hard position caps and routes uncertain or large trades to a CLI approval prompt that you must answer before anything is placed.

**No accountability.** You cannot audit what a Telegram bot is actually doing. SIBYL logs every evaluated opportunity, every submitted order, every fill price, and every approval decision to a local SQLite database. If something goes wrong, you have a complete record.

**Shared attack surface.** Telegram bots often serve hundreds of users from one server. A single vulnerability compromises everyone. SIBYL runs on your machine, for your account, and communicates with no one except the APIs it is configured to call.

---

## Features

- **Signal engine** — computes a weighted fair value from Polymarket, Manifold Markets, Kalshi, and Metaculus; filters opportunities below a configurable edge threshold
- **Arb scanner** — detects cross-market price discrepancies (Polymarket vs. Kalshi/Manifold) and related-market logical violations within Polymarket (e.g. mutually exclusive markets that don't sum to 1)
- **Kelly criterion sizing** — correct binary market form with configurable fraction cap
- **Hybrid execution** — auto-executes trades meeting confidence and size thresholds; routes everything else to a CLI approval prompt with a configurable timeout
- **Exit strategy** — monitors open positions and closes on profit target, stop-loss, or market resolution
- **Full audit trail** — every opportunity evaluated, every order placed, and every approval decision logged to a local SQLite database
- **Backtesting mode** — replay historical CSV data through the full pipeline without placing real orders

---

## Architecture

Five async components coordinated by a central `asyncio` orchestrator, communicating via typed queues — no shared mutable state.

```
DataIngester → raw_queue → SignalEngine + ArbScanner
                           → opportunity_queue → DecisionEngine
                                               → approval_queue → (CLI prompt)
                                               → order_queue   → ExecutionEngine
```

---

## Requirements

- Python 3.11+
- Polymarket CLOB API credentials
- Kalshi API credentials
- Manifold Markets and Metaculus require no authentication (public APIs)

---

## Installation

```bash
git clone <repo-url>
cd polymarket-bot
pip install -r requirements.txt
```

---

## Configuration

### 1. Set up credentials

```bash
cp .env.example .env
```

Edit `.env` and fill in your API keys:

```
POLYMARKET_API_KEY=...
POLYMARKET_API_SECRET=...
POLYMARKET_PASSPHRASE=...
KALSHI_API_KEY=...
KALSHI_API_SECRET=...
```

`.env` is gitignored and will never be committed.

### 2. Configure your watchlist

Edit `watchlist.yaml` to specify the markets to monitor. Each entry maps a Polymarket market ID to its equivalents on other platforms:

```yaml
markets:
  - polymarket_id: "your-market-id"
    question: "Will X happen by Y?"
    kalshi_id: "KALSHI-TICKER"
    manifold_id: "manifold-slug"
    metaculus_id: 12345
    group: "standalone"
```

Cross-platform IDs are only needed for arb scanning. Markets with no external mapping still benefit from signal-engine scoring using Polymarket order book momentum.

### 3. Tune parameters (optional)

All risk controls and thresholds live in `config.yaml`:

| Parameter | Default | Description |
|---|---|---|
| `bankroll_usdc` | 500 | Total capital the bot may deploy |
| `max_single_position_usdc` | 200 | Max size per trade |
| `max_total_exposure_usdc` | 1000 | Max aggregate open exposure |
| `min_edge_threshold` | 0.03 | Minimum edge (3%) to consider an opportunity |
| `auto_execute_confidence_threshold` | 0.75 | Confidence required for auto-execution |
| `auto_execute_max_size_usdc` | 50 | Max size for auto-execution |
| `kelly.max_fraction` | 0.25 | Kelly fraction cap (25% of bankroll) |
| `exit.profit_threshold` | 0.80 | Close when unrealized PnL is 80% of max gain |
| `exit.stop_loss_pct` | 0.50 | Close when unrealized loss is 50% of position |
| `approval_timeout_seconds` | 120 | Seconds before an unanswered approval expires |

---

## Usage

### Live trading

```bash
python main.py
```

Optional flags:
```bash
python main.py --config config.yaml --watchlist watchlist.yaml
```

SIBYL will:
1. Validate all required environment variables
2. Start polling all configured data sources
3. Print approval prompts to the terminal when human review is needed
4. Log everything to `audit.db` and `positions.db`

### Backtesting

```bash
python main.py --backtest ./data/
```

Place historical CSV files in the data directory:

**`<market_id>.csv`** — Polymarket price history:
```
timestamp,yes_bid,yes_ask,no_bid,no_ask,volume_24h
2025-01-01T00:00:00Z,0.38,0.42,0.58,0.62,15000.00
```

**`external_signals.csv`** (optional) — External source probabilities:
```
timestamp,market_id,source,yes_probability
2025-01-01T00:00:00Z,market-id,kalshi,0.52
```

Backtest output is printed to stdout and saved as `backtest_report.json` in the data directory.

---

## Project Structure

```
polymarket-bot/
├── main.py                     # Entry point, asyncio orchestrator
├── models.py                   # Shared dataclasses
├── config.yaml                 # Tunable parameters
├── watchlist.yaml              # Markets to monitor
├── config_loader.py            # Config validation
├── db.py                       # SQLite audit trail
├── .env.example                # Credential template
├── ingester/
│   ├── polymarket.py           # Polymarket CLOB client
│   ├── manifold.py
│   ├── kalshi.py
│   ├── metaculus.py
│   └── rate_limiter.py         # Token bucket rate limiting
├── signal_engine/
│   └── engine.py               # Weighted fair value + confidence scoring
├── arb_scanner/
│   └── scanner.py              # Cross-market and related-market arb
├── decision/
│   ├── engine.py               # Exposure checks, routing
│   └── kelly.py                # Kelly criterion sizing
├── execution/
│   ├── engine.py               # Order submission, exit conditions
│   └── position_store.py       # SQLite-backed position tracking
└── tests/
```

---

## Running Tests

```bash
pytest
```

49 tests covering signal engine, arb scanner, Kelly calculator, decision engine, execution engine, ingester clients, database layer, and the full integration pipeline.

---

## Kelly Criterion

Position sizing uses the correct binary prediction market form:

```
b = (1 - polymarket_price) / polymarket_price   # net odds
kelly_fraction = (b x p - q) / b               # p = fair_value, q = 1 - p
position_size = bankroll x min(kelly_fraction, max_fraction)
position_size = min(position_size, max_single_position_usdc)
```

Example: market priced at 0.40, fair value 0.50 → Kelly fraction = 8.3% of bankroll.

---

## License

SIBYL is dual-licensed:

**Non-commercial use** — free under the [GNU Affero General Public License v3.0](LICENSE) (AGPL-3.0). You may use, modify, and distribute SIBYL freely for personal, academic, or research purposes. If you distribute a modified version or run it as a networked service, you must release your source code under the same license.

**Commercial use** — any use of SIBYL (or a derivative) in a commercial product, trading service, SaaS platform, or for-profit operation requires a separate commercial license. Contact the author to arrange terms before shipping.

---

## Disclaimer

This bot places real money on prediction markets. Use at your own risk. Start with a small bankroll, run in backtest mode first, and verify the signal engine weights and risk parameters match your risk tolerance before going live.
