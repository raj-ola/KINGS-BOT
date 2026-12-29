import asyncio
import hashlib
import hmac
from pathlib import Path

import httpx

from kings.bybit_account import BybitDemoAccountClient


def test_credentials_file_loader_accepts_quotes_without_exposing_values(tmp_path):
    path = Path(tmp_path) / "bybit-demo.env"
    path.write_text(
        "BYBIT_API_KEY='demo-key'\nBYBIT_API_SECRET=\"demo-secret\"\n",
        encoding="utf-8",
    )

    values = BybitDemoAccountClient._read_credentials_file(path)

    assert values == {
        "BYBIT_API_KEY": "demo-key",
        "BYBIT_API_SECRET": "demo-secret",
    }


def test_authenticated_get_uses_bybit_hmac_headers_and_sorted_query():
    observed = {}

    def handler(request):
        observed["query"] = request.url.query.decode()
        observed["key"] = request.headers["X-BAPI-API-KEY"]
        observed["timestamp"] = request.headers["X-BAPI-TIMESTAMP"]
        observed["window"] = request.headers["X-BAPI-RECV-WINDOW"]
        observed["signature"] = request.headers["X-BAPI-SIGN"]
        return httpx.Response(
            200,
            json={"retCode": 0, "retMsg": "OK", "result": {}},
            request=request,
        )

    async def scenario():
        client = BybitDemoAccountClient(
            "demo-key",
            "demo-secret",
            client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        )
        try:
            await client._get(
                "/v5/account/wallet-balance",
                params={"coin": "USDT", "accountType": "UNIFIED"},
            )
        finally:
            await client.close()

    asyncio.run(scenario())

    assert observed["query"] == "accountType=UNIFIED&coin=USDT"
    assert observed["key"] == "demo-key"
    assert observed["window"] == "5000"
    payload = (
        observed["timestamp"]
        + "demo-key"
        + "5000"
        + "accountType=UNIFIED&coin=USDT"
    )
    expected = hmac.new(
        b"demo-secret",
        payload.encode(),
        hashlib.sha256,
    ).hexdigest()
    assert observed["signature"] == expected


def test_preflight_reports_permissions_and_never_enables_execution():
    def handler(request):
        if request.url.path.endswith("/query-api"):
            return httpx.Response(
                200,
                json={
                    "retCode": 0,
                    "retMsg": "OK",
                    "result": {
                        "readOnly": 0,
                        "permissions": {
                            "ContractTrade": ["Order"],
                            "Wallet": ["Withdraw"],
                        },
                    },
                },
                request=request,
            )
        return httpx.Response(
            200,
            json={
                "retCode": 0,
                "retMsg": "OK",
                "result": {
                    "accountType": "UNIFIED",
                    "list": [{"coin": [{"coin": "USDT"}]}],
                },
            },
            request=request,
        )

    async def scenario():
        client = BybitDemoAccountClient(
            "demo-key",
            "demo-secret",
            client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        )
        try:
            return await client.preflight()
        finally:
            await client.close()

    result = asyncio.run(scenario())

    assert result["authenticated"] is True
    assert result["execution_enabled"] is False
    assert "API_KEY_IS_NOT_READ_ONLY" in result["warnings"]
    assert "CONTRACT_ORDER_PERMISSION_PRESENT" in result["warnings"]
    assert "WITHDRAW_PERMISSION_PRESENT" in result["warnings"]
