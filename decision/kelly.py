def kelly_size_arb(
    edge: float,
    execution_prob: float,
    bankroll: float,
    max_fraction: float,
    max_position: float,
) -> tuple[float, float]:
    """Kelly sizing for guaranteed-profit arbitrage with execution uncertainty.

    Standard Kelly assumes the outcome probability is known. For guaranteed
    arbitrage the mathematical edge is known, but the real uncertainty is
    whether all legs will execute (non-atomic fills on a CLOB).

    Modified formula from the research paper (arXiv:2508.03474):
        b = edge / (1 - edge)        # net odds on the guaranteed payout
        f = (b*p - q) / b * sqrt(p)  # p = execution_prob, q = 1 - p

    The sqrt(p) term is a conservative penalty: it shrinks the fraction
    faster than a linear penalty as liquidity falls, matching the observed
    relationship between thin order books and failed multi-leg execution.

    Args:
        edge:           Guaranteed profit per dollar if both legs fill
                        (= P(A=YES) - P(B=YES) for implication arb).
        execution_prob: Estimated probability that all legs of the trade
                        fill successfully (0–1, from liquidity proxy).
        bankroll:       Total capital available.
        max_fraction:   Kelly fraction cap.
        max_position:   Hard cap per position in USDC.

    Returns:
        (capped_fraction, position_size_usdc)
    """
    if edge <= 0 or execution_prob <= 0:
        return 0.0, 0.0

    b = edge / (1.0 - edge)
    p = execution_prob
    q = 1.0 - p
    raw_kelly = ((b * p - q) / b) * (p ** 0.5)

    if raw_kelly <= 0:
        return 0.0, 0.0

    capped = min(raw_kelly, max_fraction)
    size = min(bankroll * capped, max_position)
    return capped, size


def kelly_size(
    polymarket_price: float,
    fair_value: float,
    bankroll: float,
    max_fraction: float,
    max_position: float,
) -> tuple[float, float]:
    """
    Compute Kelly fraction and position size in USDC.

    Binary market Kelly:
        b = (1 - price) / price   (net odds)
        p = fair_value
        q = 1 - fair_value
        kelly = (b * p - q) / b

    Returns (capped_fraction, position_size_usdc).
    """
    if polymarket_price <= 0 or polymarket_price >= 1:
        return 0.0, 0.0

    b = (1.0 - polymarket_price) / polymarket_price
    p = fair_value
    q = 1.0 - fair_value
    raw_kelly = (b * p - q) / b

    if raw_kelly <= 0:
        return 0.0, 0.0

    capped = min(raw_kelly, max_fraction)
    size = min(bankroll * capped, max_position)
    return capped, size
