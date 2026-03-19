from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal


@dataclass
class PolymarketSnapshot:
    """Price data from the Polymarket CLOB."""
    market_id: str
    question: str
    yes_bid: float
    yes_ask: float
    no_bid: float
    no_ask: float
    yes_price: float   # mid = (yes_bid + yes_ask) / 2
    no_price: float    # mid = (no_bid + no_ask) / 2
    volume_24h: float
    timestamp: datetime
    # Settlement deadline. Set by the ingester when the API returns an end date.
    # Required by the expiry arb scanner; None means expiry is unknown.
    expires_at: datetime | None = None


@dataclass
class SourceProbability:
    """Probability estimate from an external forecast source."""
    market_id: str          # Polymarket market ID this maps to
    source: str             # "manifold" | "kalshi" | "metaculus"
    yes_probability: float
    timestamp: datetime


@dataclass
class Opportunity:
    """
    A detected trading opportunity.
    polymarket_price and fair_value are always for the chosen side:
      side=YES -> polymarket_price = yes_price, fair_value = P(YES)
      side=NO  -> polymarket_price = no_price,  fair_value = 1 - P(YES)
    """
    type: Literal["signal", "arb"]
    market_id: str
    side: Literal["YES", "NO"]
    polymarket_price: float
    fair_value: float
    edge: float            # fair_value - polymarket_price
    confidence: float      # 0.0 - 1.0
    kelly_fraction: float
    position_size_usdc: float
    sources: list[str] = field(default_factory=list)
    # Estimated probability that all legs of this trade execute successfully.
    # Set by the arb scanner for multi-leg opportunities (e.g. implication arb).
    # None means single-leg — standard Kelly applies.
    execution_prob: float | None = None


@dataclass
class Order:
    opportunity: Opportunity
    status: Literal["pending_approval", "approved", "submitted", "filled", "rejected", "expired"]
    auto_executed: bool
