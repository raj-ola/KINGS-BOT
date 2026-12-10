import asyncio, logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from .models import SYMBOLS, utc_now
from .market_data import BinanceFuturesClient
from .strategy import analyze
from .storage import Store
from .notifications import notify

log = logging.getLogger("kings")

def fmt_candidate(c):
    return (f"KINGS SIGNAL — {c.symbol} {c.side}\n"
            f"Method: {c.method} | Grade: {c.grade}\n"
            f"Entry zone: {c.entry_low} – {c.entry_high}\n"
            f"Structural stop: {c.stop}\n"
            f"TP1 / TP2 / TP3: {' / '.join(map(str,c.targets))}\n"
            f"Gross R to TP1: {c.rr_to_tp1}R\n"
            f"Reason: {c.rationale}\n"
            f"Status: {c.status}\nManual execution only; no order was placed.")

class KingsManager:
    def __init__(self):
        self.client = BinanceFuturesClient()
        self.store = Store()
        self.last_scan = None

    async def scan(self):
        started = utc_now()
        summary = {"symbols": {}, "new_signals": 0, "errors": []}
        try:
            for symbol in SYMBOLS:
                try:
                    candles, price = await asyncio.gather(
                        self.client.candles_4h(symbol), self.client.ticker(symbol))
                    candidates, context = analyze(symbol, candles, price)
                    summary["symbols"][symbol] = {
                        "price": price, "context": context,
                        "candidates": [c.to_dict() for c in candidates]
                    }
                    for c in candidates:
                        if self.store.add_signal(c):
                            summary["new_signals"] += 1
                            await notify(fmt_candidate(c))
                except Exception as e:
                    log.exception("Scan failed for %s", symbol)
                    summary["errors"].append(f"{symbol}: {type(e).__name__}: {e}")
            await self._manage_open_trades()
            status = "PARTIAL" if summary["errors"] else "OK"
            self.store.record_run(status, summary, started)
            self.last_scan = utc_now()
            return {"status": status, "started_at": started, "finished_at": self.last_scan, **summary}
        except Exception:
            self.store.record_run("FAILED", summary, started)
            raise

    async def _manage_open_trades(self):
        for trade in self.store.trades(open_only=True):
            try:
                price = await self.client.ticker(trade["symbol"])
                entry, side = float(trade["entry_price"]), trade["side"]
                old_best = trade.get("best_favourable")
                best = max(old_best or entry, price) if side == "LONG" else min(old_best or entry, price)
                self.store.update_best(trade["id"], best)
                fav = (best-entry) if side == "LONG" else (entry-best)
                now_fav = (price-entry) if side == "LONG" else (entry-price)
                giveback = max(0.0, fav-now_fav)
                surrendered = (giveback/fav*100) if fav > 0 else None
                targets = __import__("json").loads(trade["targets"])
                touched = []
                for i,t in enumerate(targets[:3],1):
                    if (side=="LONG" and price>=t) or (side=="SHORT" and price<=t):
                        touched.append(f"TP{i}")
                stop_touched = (price<=trade["stop_price"]) if side=="LONG" else (price>=trade["stop_price"])
                # A ticker crossing a stop/target is observation only, never a fill/closure.
                action = "EXIT REVIEW" if stop_touched else (
                    "PROTECT PROFITS REVIEW" if surrendered is not None and surrendered >= 50 else
                    "HOLD / REVIEW STRUCTURE")
                message = (f"KINGS POSITION REVIEW — {trade['symbol']} {side}\n"
                           f"Trade ID: {trade['id']} | Entry: {entry} | Current: {price}\n"
                           f"Best favourable price: {best} | MFE: {fav:.8g}\n"
                           f"Giveback: {giveback:.8g} | MFE surrendered: "
                           f"{'unknown' if surrendered is None else f'{surrendered:.1f}%'}\n"
                           f"Observed targets: {', '.join(touched) if touched else 'none'}\n"
                           f"Stop price crossed by ticker: {stop_touched}\n"
                           f"Decision: {action}\n"
                           "Price observation is not proof of exchange execution. Confirm any fill/exit manually.")
                # Notify each hourly review; de-duplication is handled by the scan cadence.
                await notify(message)
            except Exception:
                log.exception("Could not manage trade id=%s", trade["id"])

    async def close(self):
        await self.client.close()
