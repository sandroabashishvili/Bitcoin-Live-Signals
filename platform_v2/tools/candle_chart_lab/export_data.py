"""Export real BTCUSDT candles (15m/1h/4h/1d), signals, and trades from SQLite into compact JSON for candle_chart_lab."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path("/home/sandro/SmartSignalHub/platform_v2")
MARKET_DB = ROOT / "runtime/database/smartsignalhub_market_data.sqlite3"
TRADING_DB = ROOT / "runtime/database/smartsignalhub_trading.sqlite3"
OUT_DIR = Path(__file__).resolve().parent / "data"


def _parse_ts_sec(val: Any) -> int | None:
    if val in (None, ""):
        return None
    if isinstance(val, (int, float)):
        v = int(val)
        return v // 1000 if v > 10_000_000_000 else v
    s = str(val).strip()
    if s.isdigit():
        v = int(s)
        return v // 1000 if v > 10_000_000_000 else v
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return int(dt.timestamp())
    except ValueError:
        return None


def _aggregate_candles(candles: list[list[float]], bucket_sec: int) -> list[list[float]]:
    buckets: dict[int, list[float]] = {}
    for t, o, h, l, c, v in candles:
        b = (int(t) // bucket_sec) * bucket_sec
        cur = buckets.get(b)
        if cur is None:
            buckets[b] = [b, o, h, l, c, v]
        else:
            if h > cur[2]:
                cur[2] = h
            if l < cur[3]:
                cur[3] = l
            cur[4] = c
            cur[5] = round(cur[5] + v, 4)
    return [buckets[k] for k in sorted(buckets)]


def export_candles(market_type: str) -> dict[str, list[list[float]]]:
    con = sqlite3.connect(f"file:{MARKET_DB}?mode=ro", uri=True)
    result: dict[str, list[list[float]]] = {}
    for tf, limit in (("5m", 6000), ("15m", None), ("4h", None)):
        if limit:
            rows = con.execute(
                """
                SELECT event_time_ms, open, high, low, close, volume
                FROM market_observations
                WHERE market_type = ? AND dataset = 'candles' AND symbol = 'BTCUSDT' AND timeframe = ?
                ORDER BY event_time_ms DESC
                LIMIT ?
                """,
                (market_type, tf, limit),
            ).fetchall()
            rows.reverse()
        else:
            rows = con.execute(
                """
                SELECT event_time_ms, open, high, low, close, volume
                FROM market_observations
                WHERE market_type = ? AND dataset = 'candles' AND symbol = 'BTCUSDT' AND timeframe = ?
                ORDER BY event_time_ms ASC
                """,
                (market_type, tf),
            ).fetchall()
        dedup: dict[int, list[float]] = {}
        for ts_ms, o, h, l, c, v in rows:
            if None in (ts_ms, o, h, l, c):
                continue
            t = int(ts_ms) // 1000
            dedup[t] = [t, round(float(o), 2), round(float(h), 2), round(float(l), 2), round(float(c), 2), round(float(v or 0), 3)]
        result[tf] = [dedup[k] for k in sorted(dedup)]
    con.close()
    result["1h"] = _aggregate_candles(result["15m"], 3600)
    result["1d"] = _aggregate_candles(result["4h"], 86400)
    return result


def export_spot_events() -> dict[str, Any]:
    con = sqlite3.connect(f"file:{TRADING_DB}?mode=ro", uri=True)
    signals: list[dict[str, Any]] = []
    for ts_ms, side, payload in con.execute(
        "SELECT timestamp_ms, side, payload_json FROM runtime_rows WHERE system='spot' AND family='signals' AND side IN ('BUY','SELL') ORDER BY timestamp_ms ASC"
    ):
        d = json.loads(payload)
        t = _parse_ts_sec(ts_ms or d.get("candle_close_time"))
        if not t:
            continue
        signals.append({
            "time": t,
            "side": str(side).upper(),
            "price": round(float(d.get("snapshot_price") or 0), 2),
            "score": round(float(d.get("score") or 0), 2) if d.get("score") is not None else None,
        })

    trades_by_id: dict[str, dict[str, Any]] = {}
    for payload in con.execute(
        "SELECT payload_json FROM runtime_rows WHERE system='spot' AND family='positions' ORDER BY rowid ASC"
    ):
        d = json.loads(payload[0])
        pid = str(d.get("position_id") or "")
        ex = d.get("execution") or {}
        open_ts = _parse_ts_sec(d.get("opened_at_ms") or d.get("opened_at") or d.get("decision_time"))
        if not pid or not open_ts:
            continue
        trades_by_id[pid] = {
            "id": pid,
            "side": str(d.get("side") or "BUY").upper(),
            "status": str(d.get("status") or "OPEN").upper(),
            "open_time": open_ts,
            "close_time": _parse_ts_sec(d.get("closed_at")),
            "entry": round(float(ex.get("entry_price") or d.get("signal_reference_price") or 0), 2),
            "exit": round(float(d["exit_price"]), 2) if d.get("exit_price") is not None else None,
            "tp": round(float(ex["take_profit"]), 2) if ex.get("take_profit") is not None else None,
            "sl": round(float(ex["stop_loss"]), 2) if ex.get("stop_loss") is not None else None,
            "exit_reason": d.get("exit_reason") or ("OPEN" if str(d.get("status", "")).upper() == "OPEN" else ""),
            "pnl": round(float(d.get("net_pnl") if d.get("net_pnl") is not None else (d.get("unrealized_pnl") or 0)), 2),
        }
    con.close()
    trades = sorted(trades_by_id.values(), key=lambda x: x["open_time"])
    return {"signals": signals, "trades": trades}


def export_futures_events() -> dict[str, Any]:
    con = sqlite3.connect(f"file:{TRADING_DB}?mode=ro", uri=True)
    signals: list[dict[str, Any]] = []
    for ts_ms, side, payload in con.execute(
        "SELECT timestamp_ms, side, payload_json FROM runtime_rows WHERE system='futures' AND family='futures_signals' AND side IN ('LONG','SHORT','BUY','SELL') ORDER BY timestamp_ms ASC"
    ):
        d = json.loads(payload)
        t = _parse_ts_sec(ts_ms or d.get("signal_timestamp_ms") or d.get("candle_close_time"))
        if not t:
            continue
        s = str(d.get("selected_direction") or side).upper()
        if s == "BUY":
            s = "LONG"
        elif s == "SELL":
            s = "SHORT"
        signals.append({
            "time": t,
            "side": s,
            "price": round(float(d.get("signal_reference_price") or d.get("execution_quote_price") or 0), 2),
            "status": str(d.get("permission_status") or ""),
        })

    trades_by_id: dict[str, dict[str, Any]] = {}
    for payload in con.execute(
        "SELECT payload_json FROM runtime_rows WHERE system='futures' AND family='futures_position_events' ORDER BY rowid ASC"
    ):
        d = json.loads(payload[0])
        pid = str(d.get("position_id") or "")
        ex = d.get("execution") or {}
        open_ts = _parse_ts_sec(d.get("opened_at_ms") or d.get("opened_at") or d.get("entry_decision_time"))
        if not pid or not open_ts:
            continue
        side = str(d.get("side") or "LONG").upper()
        if side == "BUY":
            side = "LONG"
        elif side == "SELL":
            side = "SHORT"
        status = str(d.get("status") or "OPEN").upper()
        trades_by_id[pid] = {
            "id": pid,
            "side": side,
            "status": status,
            "open_time": open_ts,
            "close_time": _parse_ts_sec(d.get("closed_at")),
            "entry": round(float(d.get("entry_price") or ex.get("entry_price") or 0), 2),
            "exit": round(float(d["exit_price"]), 2) if d.get("exit_price") is not None else None,
            "tp": round(float(d.get("tp_price") or ex.get("take_profit")), 2) if (d.get("tp_price") or ex.get("take_profit")) is not None else None,
            "sl": round(float(d.get("sl_price") or ex.get("stop_loss")), 2) if (d.get("sl_price") or ex.get("stop_loss")) is not None else None,
            "exit_reason": d.get("exit_reason") or ("OPEN" if status == "OPEN" else ""),
            "pnl": round(float(d.get("net_pnl") if d.get("net_pnl") is not None else (d.get("unrealized_pnl") or 0)), 2),
        }
    con.close()
    trades = sorted(trades_by_id.values(), key=lambda x: x["open_time"])
    return {"signals": signals, "trades": trades}


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for market in ("spot", "futures"):
        candles = export_candles(market)
        (OUT_DIR / f"candles_{market}.json").write_text(json.dumps(candles, separators=(",", ":")), encoding="utf-8")
        print(f"[export] candles_{market}.json: " + ", ".join(f"{k}={len(v)}" for k, v in candles.items()))

    spot_ev = export_spot_events()
    (OUT_DIR / "events_spot.json").write_text(json.dumps(spot_ev, separators=(",", ":")), encoding="utf-8")
    print(f"[export] events_spot.json: signals={len(spot_ev['signals'])}, trades={len(spot_ev['trades'])}")

    fut_ev = export_futures_events()
    (OUT_DIR / "events_futures.json").write_text(json.dumps(fut_ev, separators=(",", ":")), encoding="utf-8")
    print(f"[export] events_futures.json: signals={len(fut_ev['signals'])}, trades={len(fut_ev['trades'])}")


if __name__ == "__main__":
    main()
