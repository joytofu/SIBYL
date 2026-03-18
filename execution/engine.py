import httpx
from execution.position_store import PositionStore
from models import Order, PolymarketSnapshot

CLOB_BASE = "https://clob.polymarket.com"


class ExecutionEngine:
    def __init__(
        self,
        api_key: str,
        api_secret: str,
        passphrase: str,
        position_store: PositionStore,
        exit_config: dict,
    ):
        self._headers = {
            "POLY_API_KEY": api_key,
            "POLY_PASSPHRASE": passphrase,
        }
        self.store = position_store
        self.exit_cfg = exit_config

    async def submit_order(self, order: Order) -> dict:
        """Submit order to Polymarket CLOB. Returns API response dict."""
        opp = order.opportunity
        payload = {
            "market": opp.market_id,
            "side": opp.side,
            "type": "MARKET",
            "size": opp.position_size_usdc,
        }
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{CLOB_BASE}/order",
                json=payload,
                headers=self._headers,
            )
            resp.raise_for_status()
            return resp.json()

    def check_exit_condition(
        self, position: dict, snapshot: PolymarketSnapshot
    ) -> str | None:
        """Return exit reason if condition is met, else None."""
        entry = position["entry_price"]
        side = position["side"]

        if side == "YES":
            current = snapshot.yes_price
        else:
            current = snapshot.no_price

        max_gain = 1.0 - entry
        gain = current - entry
        loss_pct = (entry - current) / entry if current < entry else 0.0

        # Profit target
        if max_gain > 0 and gain >= self.exit_cfg["profit_threshold"] * max_gain:
            return "profit_target"

        # Stop loss
        if loss_pct >= self.exit_cfg["stop_loss_pct"]:
            return "stop_loss"

        return None
