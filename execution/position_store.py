import aiosqlite
from models import Order


class PositionStore:
    def __init__(self, path: str = "positions.db"):
        self.path = path

    async def init(self) -> None:
        async with aiosqlite.connect(self.path) as conn:
            await conn.execute("""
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
                )
            """)
            await conn.commit()

    async def open_position(self, order: Order, entry_price: float) -> int:
        opp = order.opportunity
        async with aiosqlite.connect(self.path) as conn:
            cursor = await conn.execute(
                """INSERT INTO positions (market_id, side, entry_price, size_usdc)
                   VALUES (?, ?, ?, ?)""",
                (opp.market_id, opp.side, entry_price, opp.position_size_usdc),
            )
            await conn.commit()
            return cursor.lastrowid

    async def close_position(
        self, position_id: int, exit_price: float, exit_reason: str
    ) -> None:
        async with aiosqlite.connect(self.path) as conn:
            row = await (await conn.execute(
                "SELECT entry_price, size_usdc, side FROM positions WHERE id = ?",
                (position_id,)
            )).fetchone()
            if row:
                entry_price, size_usdc, side = row
                if side == "YES":
                    pnl = (exit_price - entry_price) / entry_price * size_usdc
                else:
                    pnl = (entry_price - exit_price) / entry_price * size_usdc
                await conn.execute(
                    """UPDATE positions
                       SET status='closed', exit_price=?, exit_reason=?,
                           realized_pnl=?, closed_at=datetime('now')
                       WHERE id=?""",
                    (exit_price, exit_reason, pnl, position_id),
                )
                await conn.commit()

    async def total_open_exposure(self) -> float:
        async with aiosqlite.connect(self.path) as conn:
            cursor = await conn.execute(
                "SELECT COALESCE(SUM(size_usdc), 0) FROM positions WHERE status='open'"
            )
            row = await cursor.fetchone()
            return float(row[0])

    async def get_open_positions(self) -> list[dict]:
        async with aiosqlite.connect(self.path) as conn:
            conn.row_factory = aiosqlite.Row
            cursor = await conn.execute(
                "SELECT * FROM positions WHERE status='open'"
            )
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]
