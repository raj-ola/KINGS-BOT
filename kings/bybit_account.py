import asyncio
import hashlib
import hmac
import logging
import random
import time
from pathlib import Path
from urllib.parse import urlencode

import httpx

from .config import settings

log = logging.getLogger("kings.bybit_account")

ACCOUNT_MAX_ATTEMPTS = 2
ACCOUNT_RETRY_BASE_SECONDS = 0.5
ACCOUNT_RETRY_MAX_SECONDS = 2.0


class BybitDemoAccountError(RuntimeError):
    """Raised when a read-only Bybit Demo account check cannot complete."""


class BybitDemoAccountClient:
    """Read-only Bybit Demo Trading account client.

    This client deliberately exposes only API-key metadata and wallet-balance
    inspection. It has no order, position-management, transfer, or withdrawal
    methods.
    """

    def __init__(self, api_key, api_secret, *, client=None):
        self.api_key = self._required_credential(api_key, "BYBIT_API_KEY")
        self.api_secret = self._required_credential(api_secret, "BYBIT_API_SECRET")
        self.base = settings.bybit_demo_api_url.rstrip("/")
        self.recv_window = 5000
        self.client = client or httpx.AsyncClient(
            timeout=15.0,
            headers={"User-Agent": "KINGS-V1/1.0"},
        )

    @classmethod
    def from_credentials_file(cls, path):
        values = cls._read_credentials_file(path)
        return cls(values["BYBIT_API_KEY"], values["BYBIT_API_SECRET"])

    @staticmethod
    def _required_credential(value, name):
        if not isinstance(value, str) or not value.strip():
            raise BybitDemoAccountError(f"{name} is missing.")
        return value.strip()

    @classmethod
    def _read_credentials_file(cls, path):
        credential_path = Path(path).expanduser()
        if not credential_path.is_file():
            raise BybitDemoAccountError("Bybit Demo credential file is missing.")

        values = {}
        try:
            lines = credential_path.read_text(encoding="utf-8-sig").splitlines()
        except OSError as exc:
            raise BybitDemoAccountError("Bybit Demo credential file is unreadable.") from exc

        for raw_line in lines:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            name, value = line.split("=", 1)
            name = name.strip()
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            if name in {"BYBIT_API_KEY", "BYBIT_API_SECRET"}:
                values[name] = value

        for name in ("BYBIT_API_KEY", "BYBIT_API_SECRET"):
            cls._required_credential(values.get(name), name)

        return values

    async def close(self):
        await self.client.aclose()

    def _signed_query(self, params):
        pairs = sorted((str(key), str(value)) for key, value in (params or {}).items())
        return urlencode(pairs)

    def _headers(self, query):
        timestamp = str(int(time.time() * 1000))
        payload = f"{timestamp}{self.api_key}{self.recv_window}{query}"
        signature = hmac.new(
            self.api_secret.encode("utf-8"),
            payload.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return {
            "X-BAPI-API-KEY": self.api_key,
            "X-BAPI-TIMESTAMP": timestamp,
            "X-BAPI-RECV-WINDOW": str(self.recv_window),
            "X-BAPI-SIGN": signature,
        }

    async def _get(self, path, *, params=None):
        ordered_params = dict(
            sorted((str(key), str(value)) for key, value in (params or {}).items())
        )
        query = self._signed_query(ordered_params)
        url = f"{self.base}{path}"

        for attempt in range(1, ACCOUNT_MAX_ATTEMPTS + 1):
            try:
                response = await self.client.get(
                    url,
                    params=ordered_params or None,
                    headers=self._headers(query),
                )
                response.raise_for_status()
                body = response.json()
                if not isinstance(body, dict) or body.get("retCode") != 0:
                    code = body.get("retCode") if isinstance(body, dict) else None
                    raise BybitDemoAccountError(
                        f"Bybit Demo API rejected the request: {code}"
                    )
                result = body.get("result")
                if not isinstance(result, dict):
                    raise BybitDemoAccountError(
                        "Bybit Demo API response is missing its result object."
                    )
                return result
            except httpx.TransportError as exc:
                if attempt >= ACCOUNT_MAX_ATTEMPTS:
                    raise BybitDemoAccountError(
                        "Bybit Demo account request could not reach the API."
                    ) from exc
                delay = min(
                    ACCOUNT_RETRY_BASE_SECONDS * (2 ** (attempt - 1)),
                    ACCOUNT_RETRY_MAX_SECONDS,
                )
                await asyncio.sleep(random.uniform(delay * 0.5, delay))
            except httpx.HTTPStatusError as exc:
                raise BybitDemoAccountError(
                    "Bybit Demo account API returned an HTTP error."
                ) from exc

        raise BybitDemoAccountError("Unreachable Bybit Demo retry state.")

    async def query_api(self):
        """Return a redacted API-key permission summary."""
        result = await self._get("/v5/user/query-api")
        permissions = result.get("permissions")
        if not isinstance(permissions, dict):
            permissions = {}

        def list_permission(category):
            values = permissions.get(category, [])
            return sorted(str(value) for value in values) if isinstance(values, list) else []

        read_only = result.get("readOnly")
        return {
            "read_only": read_only == 1,
            "read_only_value": read_only,
            "contract_trade": list_permission("ContractTrade"),
            "wallet": list_permission("Wallet"),
            "spot": list_permission("Spot"),
            "derivatives": list_permission("Derivatives"),
            "ip_bound": bool(result.get("ips")),
        }

    async def wallet_balance(self, *, account_type="UNIFIED", coin="USDT"):
        """Return only non-sensitive wallet inspection metadata."""
        result = await self._get(
            "/v5/account/wallet-balance",
            params={"accountType": account_type, "coin": coin},
        )
        rows = result.get("list")
        if not isinstance(rows, list):
            raise BybitDemoAccountError("Bybit Demo wallet response has no account list.")
        return {
            "account_type": result.get("accountType", account_type),
            "accounts_returned": len(rows),
            "coin_requested": coin,
        }

    async def preflight(self):
        permissions = await self.query_api()
        wallet = await self.wallet_balance(
            account_type=settings.bybit_demo_account_type,
            coin="USDT",
        )
        warnings = []
        if not permissions["read_only"]:
            warnings.append("API_KEY_IS_NOT_READ_ONLY")
        if "Order" in permissions["contract_trade"]:
            warnings.append("CONTRACT_ORDER_PERMISSION_PRESENT")
        if "Position" in permissions["contract_trade"]:
            warnings.append("CONTRACT_POSITION_PERMISSION_PRESENT")
        if "Withdraw" in permissions["wallet"]:
            warnings.append("WITHDRAW_PERMISSION_PRESENT")
        return {
            "environment": "BYBIT_DEMO",
            "authenticated": True,
            "permissions": permissions,
            "wallet": wallet,
            "warnings": warnings,
            "execution_enabled": False,
        }
