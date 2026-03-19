from datetime import datetime, timezone
from models import PolymarketSnapshot, SourceProbability, Opportunity

RELATED_MARKET_TOLERANCE = 0.05

# Default minimum absolute edge for implication arb (from the research paper's
# $0.05 threshold — below this, non-atomic execution risk eats the profit).
IMPLICATION_ARB_MIN_EDGE = 0.05


def _estimate_exec_prob(volume_24h: float) -> float:
    """Estimate two-leg execution probability from 24h volume as a liquidity proxy.

    Logic: thin markets fail to fill both legs more often. We linearly
    interpolate between 0.50 (very illiquid, <500 volume) and 0.90
    (highly liquid, >10 000 volume). Both legs must fill, so we use the
    minimum volume of the two markets when calling this.
    """
    return max(0.50, min(0.90, 0.50 + (volume_24h / 10_000.0) * 0.40))


class ArbScanner:
    def __init__(self, arb_config: dict):
        self.polymarket_fee = arb_config["polymarket_fee_rate"]
        self.fee_rates = {
            "kalshi": arb_config["kalshi_fee_rate"],
            "manifold": arb_config["manifold_fee_rate"],
            "metaculus": 0.0,  # public API, no trading fees
        }

    def _fee_threshold(self, source: str) -> float:
        external_fee = self.fee_rates.get(source, 0.0)
        return self.polymarket_fee + external_fee

    def scan_cross_market(
        self,
        snapshot: PolymarketSnapshot,
        externals: list[SourceProbability],
    ) -> list[Opportunity]:
        opps = []
        for ext in externals:
            threshold = self._fee_threshold(ext.source)
            diff_yes = ext.yes_probability - snapshot.yes_price
            diff_no = (1.0 - ext.yes_probability) - snapshot.no_price

            if diff_yes > threshold:
                opps.append(Opportunity(
                    type="arb",
                    market_id=snapshot.market_id,
                    side="YES",
                    polymarket_price=snapshot.yes_price,
                    fair_value=ext.yes_probability,
                    edge=diff_yes,
                    confidence=0.85,
                    kelly_fraction=0.0,
                    position_size_usdc=0.0,
                    sources=[ext.source],
                ))
            elif diff_no > threshold:
                opps.append(Opportunity(
                    type="arb",
                    market_id=snapshot.market_id,
                    side="NO",
                    polymarket_price=snapshot.no_price,
                    fair_value=1.0 - ext.yes_probability,
                    edge=diff_no,
                    confidence=0.85,
                    kelly_fraction=0.0,
                    position_size_usdc=0.0,
                    sources=[ext.source],
                ))
        return opps

    def scan_expiry_arb(
        self,
        snapshot: PolymarketSnapshot,
        max_minutes_to_expiry: float = 5.0,
        min_profit_per_dollar: float = 0.02,
    ) -> list[Opportunity]:
        """Near-expiry binary arbitrage: buy both YES and NO when their sum < $1.

        Strategy (from the observation that CLOB spreads widen near settlement):

            In a binary market, exactly one of YES or NO always resolves to $1.
            If the combined ask price of both sides is below $1, you can buy
            both simultaneously and collect $1 at settlement regardless of the
            outcome — zero directional risk.

            Example (article):
                YES ask = $0.48,  NO ask = $0.49
                Total cost = $0.97
                Settlement payout = $1.00
                Guaranteed profit = $0.03 per share

        This strategy is time-gated: the opportunity is only valid when the
        market expires within `max_minutes_to_expiry`. Near expiry, market
        makers often widen spreads or withdraw liquidity, causing the
        YES_ask + NO_ask sum to dip below $1.

        IMPORTANT — this uses ASK prices (actual fill cost), not mid prices.
        Mid prices always sum to ~$1 by construction; only ask prices can
        reveal a real gap.

        The Opportunity emitted represents the combined two-leg trade:
            polymarket_price = yes_ask + no_ask   (total cost both legs)
            fair_value       = 1.0                (guaranteed payout)
            edge             = 1.0 - total_cost
            side             = "YES"  (primary leg; NO leg encoded in sources)

        Args:
            snapshot:              Current market snapshot with ask prices.
            max_minutes_to_expiry: Only scan markets expiring within this
                                   window. Default: 5 minutes.
            min_profit_per_dollar: Minimum edge to emit an opportunity.
                                   Default: 0.02 ($0.02 per dollar, covering
                                   fees and partial-fill risk).
        """
        # Expiry must be known and within the time window
        if snapshot.expires_at is None:
            return []

        now = datetime.now(timezone.utc)
        minutes_to_expiry = (snapshot.expires_at - now).total_seconds() / 60.0

        if minutes_to_expiry <= 0 or minutes_to_expiry > max_minutes_to_expiry:
            return []

        # Use ask prices — the actual prices we pay to buy each side
        total_cost = snapshot.yes_ask + snapshot.no_ask
        edge = 1.0 - total_cost

        if edge < min_profit_per_dollar:
            return []

        # Confidence scales with time: the closer to expiry, the more certain
        # the settlement is imminent (less directional risk if a leg fails).
        # Capped at 0.95 since non-atomic execution always carries some risk.
        confidence = min(0.95, 0.80 + (max_minutes_to_expiry - minutes_to_expiry)
                         / max_minutes_to_expiry * 0.15)

        # Execution probability: both legs must fill. Thin markets near expiry
        # can have very little depth, so use volume as a conservative proxy.
        exec_prob = _estimate_exec_prob(snapshot.volume_24h)

        return [Opportunity(
            type="arb",
            market_id=snapshot.market_id,
            side="YES",
            polymarket_price=total_cost,
            fair_value=1.0,
            edge=edge,
            confidence=confidence,
            kelly_fraction=0.0,
            position_size_usdc=0.0,
            sources=[
                f"expiry_arb:"
                f"YES@{snapshot.yes_ask:.3f}+NO@{snapshot.no_ask:.3f}"
                f":{minutes_to_expiry:.1f}min"
            ],
            execution_prob=exec_prob,
        )]

    def scan_implication_markets(
        self,
        snapshots: dict,
        implications: list[dict],
        min_abs_edge: float = IMPLICATION_ARB_MIN_EDGE,
    ) -> list[Opportunity]:
        """Detect implication constraint violations across related markets.

        If market A logically implies market B (A→B), then in every possible
        world where A resolves YES, B must also resolve YES. Therefore:

            P(A=YES) ≤ P(B=YES)   must always hold.

        When this is violated — i.e. P(A=YES) > P(B=YES) — a GUARANTEED
        arbitrage exists:

            Buy NO on A  (cost: 1 - P(A=YES))
            Buy YES on B (cost: P(B=YES))
            Total cost:  1 - (P(A=YES) - P(B=YES))   < $1
            Payout in all valid outcomes: $1
            Guaranteed profit: P(A=YES) - P(B=YES)   = edge

        We emit the B=YES leg as the primary opportunity (B is definitively
        underpriced). The paired A=NO hedge is noted in `sources`. The
        execution_prob field carries a liquidity-based estimate of whether
        both legs will fill, which the decision engine uses for modified
        Kelly sizing.

        Args:
            snapshots:    Current live snapshots keyed by market_id.
            implications: List of dicts with keys 'antecedent' and
                          'consequent', loaded from watchlist.yaml.
            min_abs_edge: Minimum edge required to emit an opportunity.
                          Defaults to 0.05 (the paper's $0.05 floor).
        """
        opps = []
        for impl in implications:
            ant_id = impl.get("antecedent")
            con_id = impl.get("consequent")
            if not ant_id or not con_id:
                continue

            snap_a = snapshots.get(ant_id)
            snap_b = snapshots.get(con_id)
            if snap_a is None or snap_b is None:
                continue

            # Core constraint: P(A=YES) must not exceed P(B=YES)
            edge = snap_a.yes_price - snap_b.yes_price
            if edge <= min_abs_edge:
                continue

            # Estimate fill probability from the thinner of the two markets
            min_vol = min(snap_a.volume_24h, snap_b.volume_24h)
            exec_prob = _estimate_exec_prob(min_vol)

            opps.append(Opportunity(
                type="arb",
                market_id=snap_b.market_id,
                side="YES",
                polymarket_price=snap_b.yes_price,
                # fair_value is the implied lower bound: B must be worth
                # at least as much as A since A winning forces B to win.
                fair_value=snap_a.yes_price,
                edge=edge,
                # Guaranteed arb — confidence is high but not 1.0 because
                # non-atomic execution means one leg may fill and the other not.
                confidence=0.90,
                kelly_fraction=0.0,
                position_size_usdc=0.0,
                sources=[f"implication_arb:{ant_id}→{con_id}"],
                execution_prob=exec_prob,
            ))
        return opps

    def scan_related_markets(
        self,
        snapshots: list[PolymarketSnapshot],
        group_id: str,
    ) -> list[Opportunity]:
        total = sum(s.yes_price for s in snapshots)
        if abs(total - 1.0) <= RELATED_MARKET_TOLERANCE:
            return []

        opps = []
        if total > 1.0:
            overpriced = max(snapshots, key=lambda s: s.yes_price)
            excess = total - 1.0
            opps.append(Opportunity(
                type="arb",
                market_id=overpriced.market_id,
                side="NO",
                polymarket_price=overpriced.yes_price,
                fair_value=overpriced.yes_price - excess,
                edge=excess,
                confidence=0.80,
                kelly_fraction=0.0,
                position_size_usdc=0.0,
                sources=[f"related_market_group:{group_id}"],
            ))
        elif total < 1.0:
            # Some markets are underpriced; buy the most underpriced
            underpriced = min(snapshots, key=lambda s: s.yes_price)
            deficit = 1.0 - total
            opps.append(Opportunity(
                type="arb",
                market_id=underpriced.market_id,
                side="YES",
                polymarket_price=underpriced.yes_price,
                fair_value=underpriced.yes_price + deficit,
                edge=deficit,
                confidence=0.80,
                kelly_fraction=0.0,
                position_size_usdc=0.0,
                sources=[f"related_market_group:{group_id}"],
            ))
        return opps
