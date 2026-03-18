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
