from models import PolymarketSnapshot, SourceProbability, Opportunity

RELATED_MARKET_TOLERANCE = 0.05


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
