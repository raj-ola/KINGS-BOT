import httpx
from .config import settings
from .models import Candle, SYMBOLS

class BinanceFuturesClient:
    """Public-only Binance USDⓈ-M data client. No order endpoints exist here."""
    def __init__(self):
        self.base = settings.binance_base_url.rstrip("/")
        self.client = httpx.AsyncClient(timeout=15.0, headers={"User-Agent": "KINGS-V1/1.0"})

    async def close(self):
        await self.client.aclose()

    async def ticker(self, symbol: str) -> float:
        self._check_symbol(symbol)
        r = await self.client.get(f"{self.base}/fapi/v1/ticker/price", params={"symbol": symbol})
        r.raise_for_status()
        return float(r.json()["price"])

    async def depth_snapshot(self, symbol: str, limit: int = 1000) -> dict:
        """Fetch a USD-M Futures depth snapshot for local book synchronisation."""
        self._check_symbol(symbol)

        if limit not in (5, 10, 20, 50, 100, 500, 1000):
            raise ValueError("Unsupported Binance depth snapshot limit.")

        response = await self.client.get(
            f"{self.base}/fapi/v1/depth",
            params={"symbol": symbol, "limit": limit},
        )
        response.raise_for_status()
        snapshot = response.json()

        if not isinstance(snapshot, dict) or "lastUpdateId" not in snapshot:
            raise ValueError("Invalid Binance depth snapshot response.")

        if not isinstance(snapshot.get("bids"), list) or not isinstance(snapshot.get("asks"), list):
            raise ValueError("Binance depth snapshot is missing bids or asks.")

        return snapshot

    async def candles_4h(self, symbol: str, limit: int = 180) -> list[Candle]:
        self._check_symbol(symbol)
        r = await self.client.get(f"{self.base}/fapi/v1/klines",
                                  params={"symbol": symbol, "interval": "4h", "limit": limit})
        r.raise_for_status()
        rows = r.json()
        now_ms = int(__import__("time").time() * 1000)
        # Binance includes the currently forming candle. Exclude it.
        rows = [x for x in rows if int(x[6]) < now_ms]
        return [Candle(int(x[0]), float(x[1]), float(x[2]), float(x[3]),
                       float(x[4]), float(x[5]), int(x[6])) for x in rows]

    @staticmethod
    def _check_symbol(symbol: str):
        if symbol not in SYMBOLS:
            raise ValueError(f"Symbol not permitted by KINGS: {symbol}")
