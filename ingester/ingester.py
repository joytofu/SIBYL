import asyncio
import logging
from ingester.polymarket import PolymarketIngester
from ingester.manifold import ManifoldIngester
from ingester.kalshi import KalshiIngester
from ingester.metaculus import MetaculusIngester
from ingester.rate_limiter import TokenBucket

logger = logging.getLogger(__name__)


class DataIngester:
    def __init__(
        self,
        polymarket_ingester: PolymarketIngester,
        manifold_ingester: ManifoldIngester,
        kalshi_ingester: KalshiIngester,
        metaculus_ingester: MetaculusIngester,
        watchlist: list[dict],
        polling_config: dict,
        raw_queue: asyncio.Queue,
    ):
        self.poly = polymarket_ingester
        self.manifold = manifold_ingester
        self.kalshi = kalshi_ingester
        self.metaculus = metaculus_ingester
        self.watchlist = watchlist
        self.cfg = polling_config
        self.queue = raw_queue
        self._rate_limiters = {
            "polymarket": TokenBucket(rate=1, capacity=1),
            "kalshi": TokenBucket(rate=0.5, capacity=1),
            "manifold": TokenBucket(rate=0.5, capacity=1),
            "metaculus": TokenBucket(rate=0.25, capacity=1),
        }

    async def _poll_polymarket(self) -> None:
        while True:
            for market in self.watchlist:
                try:
                    await self._rate_limiters["polymarket"].acquire()
                    snap = await self.poly.fetch_snapshot(market["polymarket_id"])
                    await self.queue.put(("polymarket_snapshot", snap))
                except Exception as e:
                    logger.warning(f"Polymarket fetch failed for {market['polymarket_id']}: {e}")
            await asyncio.sleep(self.cfg["polymarket_interval_seconds"])

    async def _poll_source(self, source: str) -> None:
        interval_key = f"{source}_interval_seconds"
        interval = self.cfg[interval_key]
        while True:
            for market in self.watchlist:
                source_id = market.get(f"{source}_id")
                if not source_id:
                    continue
                try:
                    await self._rate_limiters[source].acquire()
                    ingester_map = {
                        "manifold": self.manifold,
                        "kalshi": self.kalshi,
                        "metaculus": self.metaculus,
                    }
                    ingester = ingester_map[source]
                    if source == "manifold":
                        sp = await ingester.fetch_probability(
                            market["polymarket_id"], manifold_slug=source_id
                        )
                    elif source == "kalshi":
                        sp = await ingester.fetch_probability(
                            market["polymarket_id"], kalshi_ticker=source_id
                        )
                    else:
                        sp = await ingester.fetch_probability(
                            market["polymarket_id"], metaculus_id=source_id
                        )
                    await self.queue.put(("source_probability", sp))
                except Exception as e:
                    logger.warning(f"{source} fetch failed for {market['polymarket_id']}: {e}")
            await asyncio.sleep(interval)

    async def run(self) -> None:
        await asyncio.gather(
            self._poll_polymarket(),
            self._poll_source("manifold"),
            self._poll_source("kalshi"),
            self._poll_source("metaculus"),
        )
