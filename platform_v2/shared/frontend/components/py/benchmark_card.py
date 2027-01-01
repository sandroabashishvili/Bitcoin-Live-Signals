"""Shared Market Regime & BTC Buy-and-Hold benchmark comparison panel."""

from __future__ import annotations

import html
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

V2_ROOT = Path(__file__).resolve().parents[4]
MARKET_DB = V2_ROOT / "runtime/database/smartsignalhub_market_data.sqlite3"
SERVICE_ENV_PATH = V2_ROOT / "tools/runtime_start_system/service.env"
DEFAULT_EPOCH_START_MS = int(datetime(2027, 1, 1, 0, 15, tzinfo=UTC).timestamp() * 1000)


def _resolve_epoch_start_ms() -> int:
    """Resolve current simulation epoch start from env or service.env."""
    raw = os.environ.get("SSH_RESEARCH_ACTIVATION_CLOSE_MS", "").strip()
    if not raw and SERVICE_ENV_PATH.exists():
        for line in SERVICE_ENV_PATH.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("SSH_RESEARCH_ACTIVATION_CLOSE_MS="):
                raw = line.split("=", 1)[1].strip()
                break
    if raw:
        try:
            return int(raw) + 1 - 900_000
        except ValueError:
            pass
    return DEFAULT_EPOCH_START_MS


def _fmt_signed_pct(value: float) -> str:
    sign = "+" if value > 0 else ""
    return f"{sign}{value:.2f}%"


def _fmt_usd(value: float) -> str:
    return f"${value:,.2f}"


def _classify_regime(btc_return_pct: float) -> tuple[str, str]:
    if btc_return_pct <= -15.0:
        return "Bear Market", "value-red"
    if btc_return_pct >= 15.0:
        return "Bull Market", "value-green"
    return "Range / Sideways", "value-amber"


def build_btc_benchmark_context(
    *,
    market_type: str,
    strategy_return_pct: float | None,
    strategy_label: str,
    epoch_start_ms: int | None = None,
    market_db_path: Path = MARKET_DB,
) -> dict[str, Any] | None:
    """Compute BTC Buy & Hold return over the simulation epoch vs strategy net return."""
    if strategy_return_pct is None or not market_db_path.exists():
        return None
    resolved_epoch_start_ms = _resolve_epoch_start_ms() if epoch_start_ms is None else epoch_start_ms
    market = "futures" if market_type == "futures" else "spot"
    con = sqlite3.connect(f"file:{market_db_path}?mode=ro", uri=True)
    try:
        first_row = con.execute(
            """
            SELECT event_time_ms, close
            FROM market_observations
            WHERE market_type = ? AND dataset = 'candles' AND symbol = 'BTCUSDT'
              AND timeframe = '15m' AND event_time_ms >= ? AND close IS NOT NULL
            ORDER BY event_time_ms ASC
            LIMIT 1
            """,
            (market, resolved_epoch_start_ms),
        ).fetchone()
        last_row = con.execute(
            """
            SELECT event_time_ms, close
            FROM market_observations
            WHERE market_type = ? AND dataset = 'candles' AND symbol = 'BTCUSDT'
              AND timeframe = '15m' AND close IS NOT NULL
            ORDER BY event_time_ms DESC
            LIMIT 1
            """,
            (market,),
        ).fetchone()
    finally:
        con.close()

    if not first_row or not last_row:
        return None
    start_price = float(first_row[1])
    end_price = float(last_row[1])
    if start_price <= 0:
        return None

    btc_return_pct = ((end_price - start_price) / start_price) * 100.0
    strat_pct = float(strategy_return_pct)
    alpha_pct = strat_pct - btc_return_pct
    regime_label, regime_tone = _classify_regime(btc_return_pct)
    start_date = datetime.fromtimestamp(int(first_row[0]) / 1000, tz=UTC).strftime("%Y-%m-%d")
    end_date = datetime.fromtimestamp(int(last_row[0]) / 1000, tz=UTC).strftime("%Y-%m-%d")

    return {
        "market_type": market,
        "strategy_label": strategy_label,
        "start_date": start_date,
        "end_date": end_date,
        "start_price": round(start_price, 2),
        "end_price": round(end_price, 2),
        "btc_return_pct": round(btc_return_pct, 2),
        "strategy_return_pct": round(strat_pct, 2),
        "alpha_pct": round(alpha_pct, 2),
        "regime_label": regime_label,
        "regime_tone": regime_tone,
    }


def render_btc_benchmark_section(benchmark: dict[str, Any] | None) -> str:
    """Render a compact 4-card Market Regime & BTC Buy & Hold comparison panel."""
    if not benchmark:
        return ""

    btc_pct = float(benchmark["btc_return_pct"])
    strat_pct = float(benchmark["strategy_return_pct"])
    alpha_pct = float(benchmark["alpha_pct"])
    btc_cls = "value-green" if btc_pct > 0 else ("value-red" if btc_pct < 0 else "")
    strat_cls = "value-green" if strat_pct > 0 else ("value-red" if strat_pct < 0 else "")
    alpha_cls = "value-green" if alpha_pct > 0 else ("value-red" if alpha_pct < 0 else "")
    regime_cls = html.escape(str(benchmark.get("regime_tone") or ""))

    start_date = html.escape(str(benchmark["start_date"]))
    end_date = html.escape(str(benchmark["end_date"]))
    price_range = f"{_fmt_usd(float(benchmark['start_price']))} → {_fmt_usd(float(benchmark['end_price']))}"
    strat_label = html.escape(str(benchmark["strategy_label"]))
    regime_label = html.escape(str(benchmark["regime_label"]))

    return f"""
      <section class="grid">
        <article class="panel panel-wide">
          <div class="panel-head">
            <h2>Market Regime &amp; BTC Buy &amp; Hold Context</h2>
          </div>
          <p class="panel-intro">
            Simulation epoch ({start_date} → {end_date}) · BTCUSDT {html.escape(price_range)}.
            Strategy results should always be read together with the underlying market regime.
          </p>
          <div class="metric-grid" style="grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));">
            <div class="metric-card">
              <span>Market Regime</span>
              <strong class="{regime_cls}">{regime_label}</strong>
            </div>
            <div class="metric-card">
              <span>BTC Buy &amp; Hold</span>
              <strong class="{btc_cls}">{html.escape(_fmt_signed_pct(btc_pct))}</strong>
            </div>
            <div class="metric-card">
              <span>{strat_label}</span>
              <strong class="{strat_cls}">{html.escape(_fmt_signed_pct(strat_pct))}</strong>
            </div>
            <div class="metric-card">
              <span>Vs. Buy &amp; Hold</span>
              <strong class="{alpha_cls}">{html.escape(_fmt_signed_pct(alpha_pct))}</strong>
            </div>
          </div>
        </article>
      </section>"""
