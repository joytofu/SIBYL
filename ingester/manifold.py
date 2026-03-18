import httpx
from datetime import datetime, timezone
from models import SourceProbability


class ManifoldIngester:
    BASE = "https://api.manifold.markets/v0"

    async def fetch_probability(
        self, polymarket_id: str, manifold_slug: str
    ) -> SourceProbability:
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{self.BASE}/slug/{manifold_slug}")
            resp.raise_for_status()
            data = resp.json()
        return SourceProbability(
            market_id=polymarket_id,
            source="manifold",
            yes_probability=float(data["probability"]),
            timestamp=datetime.now(timezone.utc),
        )
