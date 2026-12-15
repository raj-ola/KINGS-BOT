from kings.storage import Store
from kings.telegram_ui import dashboard_text


def test_dashboard_uses_database_trade_history_and_performance(tmp_path):
    store = Store(tmp_path / "telegram.sqlite3")
    try:
        trade = store.add_trade({
            "symbol": "AAVEUSDT", "side": "SHORT", "entry_price": 100,
            "quantity": 2, "stop_price": 110, "targets": [90],
        })
        store.event(trade, "TP1_CONFIRMED", price=90)
        performance = dashboard_text("performance", store)
        history = dashboard_text("history", store)
        assert "Wins: 1 (100.0%)" in performance
        assert "AAVEUSDT SHORT · CLOSED · WIN · P&L 20.000000" in history
    finally:
        store.close()
