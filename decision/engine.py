import asyncio
from decision.kelly import kelly_size, kelly_size_arb
from models import Opportunity, Order


class DecisionEngine:
    def __init__(
        self,
        exec_config: dict,
        kelly_config: dict,
        bankroll: float,
        current_exposure: float = 0.0,
    ):
        self.cfg = exec_config
        self.kelly_cfg = kelly_config
        self.bankroll = bankroll
        self.current_exposure = current_exposure

    async def route(
        self,
        opp: Opportunity,
        order_queue: asyncio.Queue,
        approval_queue: asyncio.Queue,
    ) -> None:
        # 1. Exposure check
        if self.current_exposure >= self.cfg["max_total_exposure_usdc"]:
            return

        # 2. Kelly sizing
        # Implication arb opportunities carry an execution_prob field and use
        # the modified Kelly formula that accounts for non-atomic fill risk.
        if opp.execution_prob is not None:
            fraction, size = kelly_size_arb(
                edge=opp.edge,
                execution_prob=opp.execution_prob,
                bankroll=self.bankroll,
                max_fraction=self.kelly_cfg["max_fraction"],
                max_position=self.cfg["max_single_position_usdc"],
            )
        else:
            fraction, size = kelly_size(
                polymarket_price=opp.polymarket_price,
                fair_value=opp.fair_value,
                bankroll=self.bankroll,
                max_fraction=self.kelly_cfg["max_fraction"],
                max_position=self.cfg["max_single_position_usdc"],
            )

        if size <= 0:
            return

        # Check size doesn't breach remaining exposure headroom
        headroom = self.cfg["max_total_exposure_usdc"] - self.current_exposure
        if size > headroom:
            return

        opp.kelly_fraction = fraction
        opp.position_size_usdc = size

        # 3. Routing
        auto_execute = (
            opp.confidence >= self.cfg["auto_execute_confidence_threshold"]
            and size <= self.cfg["auto_execute_max_size_usdc"]
        )

        order = Order(opportunity=opp, status="pending_approval", auto_executed=auto_execute)

        if auto_execute:
            await order_queue.put(order)
        else:
            await approval_queue.put(order)
