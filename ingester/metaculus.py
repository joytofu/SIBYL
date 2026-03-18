import httpx
from datetime import datetime, timezone
from models import SourceProbability

METACULUS_BASE = "https://www.metaculus.com/api2"


class MetaculusIngester:
    async def fetch_probability(
        self, polymarket_id: str, metaculus_id: int
    ) -> SourceProbability:
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{METACULUS_BASE}/questions/{metaculus_id}/")
            resp.raise_for_status()
            data = resp.json()
        prob = data["community_prediction"]["full"]["q2"]
        return SourceProbability(
            market_id=polymarket_id,
            source="metaculus",
            yes_probability=float(prob),
            timestamp=datetime.now(timezone.utc),
        )
