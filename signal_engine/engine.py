import statistics
from models import PolymarketSnapshot, SourceProbability, Opportunity


class SignalEngine:
    def __init__(self, source_weights: dict[str, float], min_edge_threshold: float):
        self.weights = source_weights
        self.min_edge = min_edge_threshold

    def evaluate(
        self,
        snapshot: PolymarketSnapshot,
        sources: list[SourceProbability],
    ) -> Opportunity | None:
        weighted_sum = 0.0
        weight_total = 0.0
        source_probs: list[float] = []

        for sp in sources:
            w = self.weights.get(sp.source, 0.0)
            weighted_sum += sp.yes_probability * w
            weight_total += w
            source_probs.append(sp.yes_probability)

        momentum_weight = self.weights.get("polymarket_momentum", 0.0)
        weighted_sum += snapshot.yes_price * momentum_weight
        weight_total += momentum_weight

        if weight_total == 0:
            return None

        fair_value_yes = weighted_sum / weight_total

        variance = statistics.variance(source_probs) if len(source_probs) > 1 else 0.0
        liquidity_factor = min(1.0, snapshot.volume_24h / 10_000)
        disagreement_penalty = min(1.0, variance * 10)
        base_confidence = 0.5

        yes_edge = fair_value_yes - snapshot.yes_price
        no_edge = (1.0 - fair_value_yes) - snapshot.no_price

        if yes_edge >= no_edge and yes_edge >= self.min_edge:
            side = "YES"
            polymarket_price = snapshot.yes_price
            fair_value = fair_value_yes
            edge = yes_edge
        elif no_edge > yes_edge and no_edge >= self.min_edge:
            side = "NO"
            polymarket_price = snapshot.no_price
            fair_value = 1.0 - fair_value_yes
            edge = no_edge
        else:
            return None

        confidence = max(0.0, min(1.0,
            base_confidence
            + min(edge * 3, 0.4)
            + liquidity_factor * 0.1
            - disagreement_penalty
        ))

        return Opportunity(
            type="signal",
            market_id=snapshot.market_id,
            side=side,
            polymarket_price=polymarket_price,
            fair_value=fair_value,
            edge=edge,
            confidence=confidence,
            kelly_fraction=0.0,
            position_size_usdc=0.0,
            sources=[sp.source for sp in sources] + ["polymarket_momentum"],
        )
