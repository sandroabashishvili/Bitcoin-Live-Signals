"""Shared Live BTCUSDT Candlestick Chart widget renderer and JSON data exporter."""

from __future__ import annotations

import html
import json
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

V2_ROOT = Path(__file__).resolve().parents[4]
MARKET_DB = V2_ROOT / "runtime/database/smartsignalhub_market_data.sqlite3"
TRADING_DB = V2_ROOT / "runtime/database/smartsignalhub_trading.sqlite3"


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with tmp_path.open("w", encoding="utf-8") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp_path, path)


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


def export_live_chart_data(market_type: str, out_dir: Path) -> None:
    """Export candles_{market}.json and events_{market}.json from live SQLite DBs."""
    if not MARKET_DB.exists() or not TRADING_DB.exists():
        return
    market = "futures" if market_type == "futures" else "spot"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Candles (bounded limits so exported JSON stays fast and compact long-term)
    candles_out: dict[str, list[list[float]]] = {}
    con = sqlite3.connect(f"file:{MARKET_DB}?mode=ro", uri=True)
    try:
        for tf, limit in (("5m", 6000), ("15m", 6000), ("4h", 1500)):
            rows = con.execute(
                """
                SELECT event_time_ms, open, high, low, close, volume
                FROM market_observations
                WHERE market_type = ? AND dataset = 'candles' AND symbol = 'BTCUSDT' AND timeframe = ?
                ORDER BY event_time_ms DESC
                LIMIT ?
                """,
                (market, tf, limit),
            ).fetchall()
            rows.reverse()
            dedup: dict[int, list[float]] = {}
            for ts_ms, o, h, l, c, v in rows:
                if None in (ts_ms, o, h, l, c):
                    continue
                t = int(ts_ms) // 1000
                dedup[t] = [t, round(float(o), 2), round(float(h), 2), round(float(l), 2), round(float(c), 2), round(float(v or 0), 3)]
            candles_out[tf] = [dedup[k] for k in sorted(dedup)]
    finally:
        con.close()
    candles_out["1h"] = _aggregate_candles(candles_out.get("15m", []), 3600)
    candles_out["1d"] = _aggregate_candles(candles_out.get("4h", []), 86400)
    _atomic_write_text(out_dir / f"candles_{market}.json", json.dumps(candles_out, separators=(",", ":")))

    # 2. Positions / Trades
    tcon = sqlite3.connect(f"file:{TRADING_DB}?mode=ro", uri=True)
    trades_by_id: dict[str, dict[str, Any]] = {}
    try:
        if market == "spot":
            q = "SELECT payload_json FROM runtime_rows WHERE system='spot' AND family='positions' ORDER BY rowid ASC"
            for (payload,) in tcon.execute(q):
                d = json.loads(payload)
                pid = str(d.get("position_id") or "")
                ex = d.get("execution") or {}
                open_ts = _parse_ts_sec(d.get("opened_at_ms") or d.get("opened_at") or d.get("decision_time"))
                if not pid or not open_ts:
                    continue
                status = str(d.get("status") or "OPEN").upper()
                pm = d.get("position_management") or {}
                exit_reason = str(d.get("exit_reason") or ("OPEN" if status == "OPEN" else ""))
                lock_active = bool(pm.get("activated") or pm.get("active") or d.get("profit_lock_active"))
                lock_raw = (
                    pm.get("protected_stop") or d.get("exit_price")
                    if "lock" in exit_reason.lower()
                    else (pm.get("protected_stop") if (status == "OPEN" and lock_active) else None)
                )
                trades_by_id[pid] = {
                    "id": pid,
                    "side": str(d.get("side") or "BUY").upper(),
                    "status": status,
                    "open_time": open_ts,
                    "close_time": _parse_ts_sec(d.get("closed_at")),
                    "entry": round(float(ex.get("entry_price") or d.get("signal_reference_price") or 0), 2),
                    "exit": round(float(d["exit_price"]), 2) if d.get("exit_price") is not None else None,
                    "tp": round(float(ex["take_profit"]), 2) if ex.get("take_profit") is not None else None,
                    "sl": round(float(ex["stop_loss"]), 2) if ex.get("stop_loss") is not None else None,
                    "lock": round(float(lock_raw), 2) if lock_raw is not None else None,
                    "exit_reason": exit_reason,
                    "pnl": round(float(d.get("net_pnl") if d.get("net_pnl") is not None else (d.get("unrealized_pnl") or 0)), 2),
                }
        else:
            q = "SELECT payload_json FROM runtime_rows WHERE system='futures' AND family='futures_position_events' ORDER BY rowid ASC"
            for (payload,) in tcon.execute(q):
                d = json.loads(payload)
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
                tp_raw = d.get("tp_price") if d.get("tp_price") is not None else ex.get("take_profit")
                sl_raw = d.get("sl_price") if d.get("sl_price") is not None else ex.get("stop_loss")
                pm = d.get("position_management") or {}
                exit_reason = str(d.get("exit_reason") or ("OPEN" if status == "OPEN" else ""))
                lock_active = bool(pm.get("activated") or pm.get("active") or d.get("profit_lock_active"))
                lock_raw = (
                    pm.get("protected_stop") or d.get("exit_price")
                    if "lock" in exit_reason.lower()
                    else (pm.get("protected_stop") if (status == "OPEN" and lock_active) else None)
                )
                trades_by_id[pid] = {
                    "id": pid,
                    "side": side,
                    "status": status,
                    "open_time": open_ts,
                    "close_time": _parse_ts_sec(d.get("closed_at")),
                    "entry": round(float(d.get("entry_price") or ex.get("entry_price") or 0), 2),
                    "exit": round(float(d["exit_price"]), 2) if d.get("exit_price") is not None else None,
                    "tp": round(float(tp_raw), 2) if tp_raw is not None else None,
                    "sl": round(float(sl_raw), 2) if sl_raw is not None else None,
                    "lock": round(float(lock_raw), 2) if lock_raw is not None else None,
                    "exit_reason": exit_reason,
                    "pnl": round(float(d.get("net_pnl") if d.get("net_pnl") is not None else (d.get("unrealized_pnl") or 0)), 2),
                }
    finally:
        tcon.close()
    trades = sorted(trades_by_id.values(), key=lambda x: x["open_time"])
    _atomic_write_text(out_dir / f"events_{market}.json", json.dumps({"trades": trades}, separators=(",", ":")))


def render_live_candle_chart_section(
    *,
    market: str,
    title: str = "",
    intro: str = "",
    table_collapsed: bool = False,
) -> str:
    badge = "Futures 5x" if market == "futures" else "Spot"
    collapsed_cls = " collapsed" if table_collapsed else ""
    toggle_label = "▾ Show Table" if table_collapsed else "▴ Hide"
    head_html = f'<div class="panel-head"><h2>{html.escape(title)}</h2></div>' if title else ""
    intro_html = f'<p class="panel-intro">{html.escape(intro)}</p>' if intro else ""
    side_filter_html = (
        """<div class="toolbar-group chart-filter-group" id="chart-filter-side">
                    <button class="btn active" type="button" data-side="ALL">All</button>
                    <button class="btn" type="button" data-side="LONG">Long</button>
                    <button class="btn" type="button" data-side="SHORT">Short</button>
                  </div>"""
        if market == "futures"
        else ""
    )
    return f"""
        <article class="panel panel-wide overview-live-chart-panel">
          {head_html}
          {intro_html}
          <div class="ssh-candle-widget" data-market="{html.escape(market)}">
            <section class="chart-card" id="chart-card">
              <header class="lab-topbar">
                <div class="lab-brand">
                  <span class="lab-brand-title">BTCUSDT · {html.escape(badge)}</span>
                  <span class="lab-badge">Live Data</span>
                </div>

                <div class="toolbar-group" id="tf-group">
                  <span class="toolbar-label">Candle</span>
                  <button class="btn" type="button" data-tf="5m">5m</button>
                  <button class="btn active" type="button" data-tf="15m">15m</button>
                  <button class="btn" type="button" data-tf="1h">1h</button>
                  <button class="btn" type="button" data-tf="4h">4h</button>
                  <button class="btn" type="button" data-tf="1d">1d</button>
                </div>

                <div class="toolbar-group" id="toggle-group">
                  <button class="btn toggle-on" type="button" id="toggle-trades" title="Show Entry/Exit markers">✓ Positions</button>
                  <button class="btn toggle-on" type="button" id="toggle-links" title="Connect Entry to Exit with lines">✓ Links</button>
                  <button class="btn" type="button" id="toggle-volume">Vol</button>
                  <button class="btn" type="button" id="toggle-ema20">EMA 20</button>
                  <button class="btn" type="button" id="toggle-ema50">EMA 50</button>
                  <button class="btn" type="button" id="toggle-ema200">EMA 200</button>
                </div>
              </header>

              <div class="ohlc-legend">
                <div class="ohlc-values" id="ohlc-values">Loading BTCUSDT data...</div>
                <div class="toolbar-group">
                  {side_filter_html}
                  <div class="toolbar-group chart-filter-group" id="chart-filter-outcome">
                    <button class="btn active" type="button" data-outcome="ALL">All</button>
                    <button class="btn" type="button" data-outcome="TP">TP</button>
                    <button class="btn" type="button" data-outcome="SL">SL</button>
                    <button class="btn" type="button" data-outcome="LOCK">Lock</button>
                  </div>
                  <button class="btn btn-clear-pos" type="button" id="clear-lines" style="display:none;" title="Clear highlighted position (Esc)">✕ Clear</button>
                </div>
              </div>

              <div class="chart-body">
                <aside class="draw-rail" id="draw-rail" aria-label="Drawing tools">
                  <button class="rail-btn active" type="button" data-tool="cursor" title="Cursor / Pan &amp; Zoom (Esc)">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 3v18M3 12h18"/><circle cx="12" cy="12" r="2"/></svg>
                  </button>
                  <button class="rail-btn" type="button" data-tool="trend" title="Trend Line (click 2 points)">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="5" cy="19" r="2"/><circle cx="19" cy="5" r="2"/><path d="M6.5 17.5L17.5 6.5"/></svg>
                  </button>
                  <button class="rail-btn" type="button" data-tool="ray" title="Ray / Extended Line (click 2 points)">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="5" cy="18" r="2"/><path d="M6.5 16.5L20 5"/><path d="M15 5h5v5"/></svg>
                  </button>
                  <button class="rail-btn" type="button" data-tool="hline" title="Horizontal Price Line (1 click)">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 12h18"/><circle cx="12" cy="12" r="2.2"/></svg>
                  </button>
                  <button class="rail-btn" type="button" data-tool="vline" title="Vertical Time Line (1 click)">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 3v18"/><circle cx="12" cy="12" r="2.2"/></svg>
                  </button>
                  <button class="rail-btn" type="button" data-tool="fib" title="Fibonacci Retracement (click High/Low)">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M4 5h16M4 10h16M4 14h16M4 19h16"/><circle cx="6" cy="5" r="1.4"/><circle cx="18" cy="19" r="1.4"/></svg>
                  </button>
                  <button class="rail-btn" type="button" data-tool="box" title="Price Zone / Rectangle (click 2 corners)">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="4" y="6" width="16" height="12" rx="1.5"/></svg>
                  </button>
                  <button class="rail-btn" type="button" data-tool="ruler" title="Measure / Ruler (Δ$, Δ%, bars)">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 16L16 4l4 4L8 20zM9.5 10.5l2 2M12.5 7.5l2 2M6.5 13.5l2 2"/></svg>
                  </button>
                  <button class="rail-btn" type="button" data-tool="zoom" title="Zoom In Box (select area to magnify)">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5M11 8v6M8 11h6"/></svg>
                  </button>
                  <button class="rail-btn" type="button" data-tool="text" title="Text Note (click to place label)">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M5 6h14M12 6v13M9 19h6"/></svg>
                  </button>
                  <div class="rail-sep"></div>
                  <button class="rail-btn" type="button" id="btn-undo-drawing" title="Undo Last Drawing (Ctrl+Z)">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M9 14L4 9l5-5"/><path d="M4 9h10a6 6 0 0 1 0 12h-3"/></svg>
                  </button>
                  <button class="rail-btn" type="button" id="btn-toggle-drawings" title="Hide / Show Drawings">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6-10-6-10-6z"/><circle cx="12" cy="12" r="2.5"/></svg>
                  </button>
                  <button class="rail-btn rail-danger" type="button" id="btn-clear-drawings" title="Clear All Drawings">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v6M14 11v6"/></svg>
                  </button>
                </aside>

                <div class="chart-stage" id="chart-stage">
                  <div id="chart-container"></div>
                  <canvas id="overlay-canvas"></canvas>

                  <div id="draw-style-bar" class="draw-style-bar">
                    <span class="ds-label" id="ds-tool-name">Tool</span>
                    <div class="ds-colors" id="ds-colors">
                      <button class="swatch active" type="button" data-color="#f0b90b" style="background:#f0b90b" title="Gold"></button>
                      <button class="swatch" type="button" data-color="#38bdf8" style="background:#38bdf8" title="Blue"></button>
                      <button class="swatch" type="button" data-color="#0ecb81" style="background:#0ecb81" title="Green"></button>
                      <button class="swatch" type="button" data-color="#f6465d" style="background:#f6465d" title="Red"></button>
                      <button class="swatch" type="button" data-color="#c084fc" style="background:#c084fc" title="Purple"></button>
                      <button class="swatch" type="button" data-color="#eaecef" style="background:#eaecef" title="White"></button>
                    </div>
                    <div class="ds-sep"></div>
                    <div class="toolbar-group" id="ds-widths">
                      <button class="btn" type="button" data-width="1">1px</button>
                      <button class="btn active" type="button" data-width="2">2px</button>
                      <button class="btn" type="button" data-width="3">3px</button>
                      <button class="btn" type="button" data-width="4">4px</button>
                    </div>
                    <div class="ds-sep"></div>
                    <div class="toolbar-group" id="ds-styles">
                      <button class="btn active" type="button" data-style="solid" title="Solid line">───</button>
                      <button class="btn" type="button" data-style="dashed" title="Dashed line">- - -</button>
                      <button class="btn" type="button" data-style="dotted" title="Dotted line">···</button>
                    </div>
                    <button class="btn btn-del-selected" type="button" id="ds-delete" style="display:none;" title="Delete selected drawing (Del)">🗑 Delete</button>
                  </div>

                  <div id="chart-context-menu" class="chart-context-menu" role="menu"></div>
                  <div id="hover-tooltip" class="hover-tooltip"></div>
                </div>
              </div>

              <div class="chart-footer-bar">
                <div class="toolbar-group" id="range-group">
                  <span class="toolbar-label">View</span>
                  <button class="btn" type="button" data-days="1">1D</button>
                  <button class="btn active" type="button" data-days="3">3D</button>
                  <button class="btn" type="button" data-days="14">14D</button>
                  <button class="btn" type="button" data-days="30">1M</button>
                  <button class="btn" type="button" data-days="90">3M</button>
                  <button class="btn" type="button" data-days="0">ALL</button>
                </div>

                <div class="selected-trade-banner" id="selected-trade-banner"></div>

                <div class="toolbar-group footer-right-group">
                  <span class="utc-clock" id="utc-clock"></span>
                  <div class="toolbar-group chart-actions-group">
                    <button class="btn btn-mobile-draw" type="button" id="btn-mobile-draw" title="Toggle drawing tools">✏️</button>
                    <button class="btn" type="button" id="btn-refresh" title="Refresh data &amp; reset chart view">↻</button>
                    <button class="btn" type="button" id="btn-shot" title="Download chart PNG">📷</button>
                    <button class="btn" type="button" id="btn-fs" title="Toggle Fullscreen">⛶</button>
                  </div>
                  <div class="toolbar-group" id="scale-group">
                    <button class="btn" type="button" data-scale="pct" title="Percentage scale">%</button>
                    <button class="btn" type="button" data-scale="log" title="Logarithmic scale">Log</button>
                    <button class="btn active" type="button" id="btn-auto-scale" title="Auto-fit price scale">Auto</button>
                  </div>
                </div>
              </div>
            </section>

            <section class="trades-card{collapsed_cls}" id="trades-card">
              <div class="trades-head">
                <div class="trades-head-left">
                  <h3 id="trades-title">Recorded Positions</h3>
                  <div class="kpi-strip" id="kpi-strip"></div>
                </div>

                <div class="trades-head-right">
                  <div class="trades-filters" id="trades-filters-wrap">
                    <input type="search" id="filter-search" class="filter-input" placeholder="Search #ID, date, price..." />
                    <select id="filter-sort" class="filter-select" aria-label="Sort trades">
                      <option value="newest">Newest</option>
                      <option value="oldest">Oldest</option>
                      <option value="best">Best PnL</option>
                      <option value="worst">Worst PnL</option>
                    </select>
                  </div>
                  <button class="btn btn-collapse" type="button" id="btn-toggle-table" title="Expand / Collapse positions table">{toggle_label}</button>
                </div>
              </div>

              <div id="trades-body">
                <div class="trades-table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>#</th>
                        <th>Side</th>
                        <th>Opened → Closed (UTC)</th>
                        <th>Entry → Exit</th>
                        <th>TP / SL Targets</th>
                        <th>Outcome</th>
                        <th>Net PnL</th>
                      </tr>
                    </thead>
                    <tbody id="trades-tbody"></tbody>
                  </table>
                </div>

                <div class="table-pager">
                  <span id="pager-info" class="pager-info"></span>
                  <div class="toolbar-group">
                    <select id="page-size-select" class="filter-select" aria-label="Rows per page">
                      <option value="5" selected>5 rows</option>
                      <option value="15">15 rows</option>
                      <option value="50">50 rows</option>
                    </select>
                    <button class="btn" type="button" id="page-prev">← Prev</button>
                    <button class="btn" type="button" id="page-next">Next →</button>
                  </div>
                </div>
              </div>
            </section>
          </div>
        </article>
"""


def render_live_candle_chart_scripts(
    *,
    market: str,
    base_prefix: str = "../../../shared/frontend/charts/live_candle_chart",
    data_base: str = "./data",
) -> str:
    cfg = json.dumps({"market": market, "dataBase": data_base}, ensure_ascii=True)
    return (
        f"<script>window.__SSH_LIVE_CHART_CONFIG__ = {cfg};</script>\n"
        '    <script src="https://unpkg.com/lightweight-charts@4.2.1/dist/lightweight-charts.standalone.production.js"></script>\n'
        f'    <script type="module" src="{base_prefix}/js/main.js?v=20261229-1"></script>'
    )
