import json
import aiosqlite
from datetime import datetime, timezone
from models import Opportunity, Order


class AuditDB:
    def __init__(self, path: str = "audit.db"):
        self.path = path

    async def init(self) -> None:
        async with aiosqlite.connect(self.path) as conn:
            await conn.executescript("""
                CREATE TABLE IF NOT EXISTS opportunities (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    market_id TEXT NOT NULL,
                    type TEXT NOT NULL,
                    side TEXT NOT NULL,
                    polymarket_price REAL,
                    fair_value REAL,
                    edge REAL,
                    confidence REAL,
                    kelly_fraction REAL,
                    position_size_usdc REAL,
                    sources TEXT,
                    action TEXT,
                    reason TEXT,
                    created_at TEXT DEFAULT (datetime('now'))
                );

                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    market_id TEXT NOT NULL,
                    type TEXT NOT NULL,
                    side TEXT NOT NULL,
                    polymarket_price REAL,
                    fair_value REAL,
                    edge REAL,
                    position_size_usdc REAL,
                    status TEXT,
                    auto_executed INTEGER,
                    fill_price REAL,
                    realized_pnl REAL,
                    created_at TEXT DEFAULT (datetime('now'))
                );

                CREATE TABLE IF NOT EXISTS positions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    market_id TEXT NOT NULL,
                    side TEXT NOT NULL,
                    entry_price REAL,
                    size_usdc REAL,
                    status TEXT DEFAULT 'open',
                    exit_reason TEXT,
                    exit_price REAL,
                    realized_pnl REAL,
                    opened_at TEXT DEFAULT (datetime('now')),
                    closed_at TEXT
                );
            """)
            await conn.commit()

    async def log_opportunity(
        self, opp: Opportunity, action: str, reason: str = ""
    ) -> None:
        async with aiosqlite.connect(self.path) as conn:
            await conn.execute(
                """INSERT INTO opportunities
                   (market_id, type, side, polymarket_price, fair_value, edge,
                    confidence, kelly_fraction, position_size_usdc, sources, action, reason)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    opp.market_id, opp.type, opp.side, opp.polymarket_price,
                    opp.fair_value, opp.edge, opp.confidence, opp.kelly_fraction,
                    opp.position_size_usdc, json.dumps(opp.sources), action, reason,
                ),
            )
            await conn.commit()

    async def log_order(
        self, order: Order, fill_price: float | None, realized_pnl: float | None
    ) -> None:
        opp = order.opportunity
        async with aiosqlite.connect(self.path) as conn:
            await conn.execute(
                """INSERT INTO orders
                   (market_id, type, side, polymarket_price, fair_value, edge,
                    position_size_usdc, status, auto_executed, fill_price, realized_pnl)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    opp.market_id, opp.type, opp.side, opp.polymarket_price,
                    opp.fair_value, opp.edge, opp.position_size_usdc,
                    order.status, int(order.auto_executed), fill_price, realized_pnl,
                ),
            )
            await conn.commit()

    async def get_opportunities(self, market_id: str) -> list[dict]:
        async with aiosqlite.connect(self.path) as conn:
            conn.row_factory = aiosqlite.Row
            cursor = await conn.execute(
                "SELECT * FROM opportunities WHERE market_id = ?", (market_id,)
            )
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    async def get_orders(self, market_id: str) -> list[dict]:
        async with aiosqlite.connect(self.path) as conn:
            conn.row_factory = aiosqlite.Row
            cursor = await conn.execute(
                "SELECT * FROM orders WHERE market_id = ?", (market_id,)
            )
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]
