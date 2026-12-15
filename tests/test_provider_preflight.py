import asyncio
from types import SimpleNamespace

import scripts.provider_preflight as preflight


class FakeBinance:
    async def ticker(self, symbol):
        return 12.5

    async def candles_4h(self, symbol):
        return [SimpleNamespace(close_time=1000 + i) for i in range(30)]

    async def close(self):
        return None


def test_preflight_always_checks_core_binance_and_optional_disabled(monkeypatch, capsys):
    monkeypatch.setattr(preflight, "BinanceFuturesClient", FakeBinance)
    monkeypatch.setattr(preflight, "SYMBOLS", ("NEARUSDT",))
    monkeypatch.setattr(preflight.settings, "blockmetric_enabled", False)
    monkeypatch.setattr(preflight.settings, "bingx_enabled", False)
    result = asyncio.run(preflight.main())
    output = capsys.readouterr().out
    assert result == 0
    assert '"binance:NEARUSDT"' in output
    assert '"status": "PASS"' in output
    assert '"telegram_test": "NOT_REQUESTED"' in output


def test_preflight_sends_telegram_only_when_explicitly_requested(monkeypatch, capsys):
    monkeypatch.setattr(preflight, "BinanceFuturesClient", FakeBinance)
    monkeypatch.setattr(preflight, "SYMBOLS", ("NEARUSDT",))
    monkeypatch.setattr(preflight.settings, "blockmetric_enabled", False)
    monkeypatch.setattr(preflight.settings, "bingx_enabled", False)
    monkeypatch.setattr(preflight.settings, "telegram_bot_token", "test-token")
    monkeypatch.setattr(preflight.settings, "telegram_chat_id", "test-chat")
    sent = []

    async def fake_notify(message):
        sent.append(message)
        return True

    monkeypatch.setattr(preflight, "notify", fake_notify)
    result = asyncio.run(preflight.main(telegram_test=True))
    output = capsys.readouterr().out
    assert result == 0
    assert len(sent) == 1
    assert '"telegram_test": "PASS"' in output
