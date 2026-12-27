"""Snapshot-card render helpers for the Overview page."""

from __future__ import annotations

from typing import Any

from platform_v2.spot.dashboard.explanation_system import render_explanation_anchor

from .formatting import escape, fmt_number, strong


def render_trade_outcomes_snapshot(payload: dict[str, Any]) -> str:
    items = payload.get("trade_outcomes_snapshot_items") or []
    parts: list[str] = []
    for item in items:
        label = str(item.get("label", "—"))
        value_html = strong(item.get("value", "—"), kind=str(item.get("kind") or "generic"))
        label_html = f"<span>{escape(label)}</span>"
        if label in {"Force Close", "Force Close Events"}:
            label_html = (
                '<span class="metric-label-with-action">'
                f"<span>{escape(label)}</span>"
                f"{render_explanation_anchor(key='overview.trade_outcomes_snapshot.force_close', label_html='')}"
                "</span>"
            )
        parts.append(f'<div class="metric-card">{label_html}{value_html}</div>')
    return "".join(parts)


def _fmt_usd(value: Any) -> str:
    formatted = fmt_number(value)
    if formatted == "—":
        return "—"
    try:
        return f"${float(value):,.2f}"
    except (TypeError, ValueError):
        return f"${formatted}"


def _to_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _render_rr_bar(entry: float | None, tp: float | None, sl: float | None) -> tuple[str, str, str]:
    if not entry or not tp or not sl or entry <= 0:
        return "", "", ""
    tp_pct = ((tp - entry) / entry) * 100.0
    sl_pct = ((sl - entry) / entry) * 100.0
    risk = abs(entry - sl)
    reward = abs(tp - entry)
    rr = reward / risk if risk > 0 else 0.0
    total = risk + reward
    risk_w = max(16.0, min(70.0, (risk / total) * 100.0)) if total > 0 else 33.0
    reward_w = 100.0 - risk_w
    tp_tag = f" ({tp_pct:+.2f}%)"
    sl_tag = f" ({sl_pct:+.2f}%)"
    bar_html = f"""
          <div class="signal-rr-wrap" aria-label="Risk to reward plan">
            <div class="signal-rr-labels">
              <span class="value-red">Risk {sl_pct:+.2f}%</span>
              <span class="signal-rr-chip">R:R <strong>1 : {rr:.2f}</strong></span>
              <span class="value-green">Target {tp_pct:+.2f}%</span>
            </div>
            <div class="signal-rr-track">
              <span class="signal-rr-risk" style="width:{risk_w:.1f}%"></span>
              <span class="signal-rr-entry-pin" title="Entry"></span>
              <span class="signal-rr-reward" style="width:{reward_w:.1f}%"></span>
            </div>
          </div>"""
    return bar_html, tp_tag, sl_tag


def render_primary_signal(payload: dict[str, Any]) -> str:
    signal = payload["latest_signal"] or {}
    order = payload["latest_order"] or {}
    position = payload.get("latest_position") or {}
    denied_entry = payload.get("latest_denied_entry") or {}
    setup = signal.get("theoretical_setup") or {}
    signal_side = str(signal.get("side") or "NO_SIGNAL").upper()

    execution = position.get("execution") or {}
    is_active = signal_side == "BUY"
    entry_raw = _to_float(execution.get("entry_price") or setup.get("entry_price")) if is_active else None
    tp_raw = _to_float(execution.get("take_profit") or setup.get("take_profit")) if is_active else None
    sl_raw = _to_float(execution.get("stop_loss") or setup.get("stop_loss")) if is_active else None

    entry_value = _fmt_usd(entry_raw) if is_active else "—"
    take_profit_value = _fmt_usd(tp_raw) if is_active else "—"
    stop_loss_value = _fmt_usd(sl_raw) if is_active else "—"
    price_value = _fmt_usd(signal.get("snapshot_price"))
    rr_bar_html, tp_pct_tag, sl_pct_tag = _render_rr_bar(entry_raw, tp_raw, sl_raw)

    is_filled = order.get("status") == "FILLED" or bool(position)
    summary_text = ""
    if is_filled and is_active:
        entry_status = "Opened"
        status_class = "value-green"
        state_cls = "signal-state-buy"
        pill_label = "ACTIVE BUY SIGNAL"
    elif denied_entry and is_active:
        entry_status = "Skipped by Risk Filter"
        status_class = "value-amber"
        state_cls = "signal-state-filtered"
        pill_label = "FILTERED · BUY SKIPPED"
    elif signal_side == "NO_SIGNAL":
        entry_status = "Waiting (Logic Filter)"
        status_class = "value-muted"
        state_cls = "signal-state-standby"
        pill_label = "MONITORING · NO SIGNAL"
        summary_text = "Scanning 15m candles automatically every 15 minutes."
    else:
        entry_status = "No Action"
        status_class = "value-muted"
        state_cls = "signal-state-standby"
        pill_label = "MONITORING · NO SIGNAL"
        summary_text = "Scanning 15m candles automatically every 15 minutes."

    def _clean_ts(val: Any) -> str:
        s = str(val or "").strip()
        if not s:
            return "—"
        s = s.replace("T", " ").rstrip("Z")
        return f"{s[:16]} UTC" if len(s) >= 16 else s

    updated_time = escape(
        _clean_ts(
            position.get("opened_at")
            or position.get("decision_time")
            or signal.get("decision_time")
            or signal.get("candle_close_time")
        )
    )
    summary_html = f'\n              <p class="signal-hero-summary">{escape(summary_text)}</p>' if summary_text else ""
    entry_expl = render_explanation_anchor(key="overview.primary_signal.entry_status", label_html="")

    if is_active:
        plan_html = f"""
          <div class="signal-plan-grid">
            <div class="signal-plan-cell"><span>Execution Entry</span><strong>{escape(entry_value)}</strong></div>
            <div class="signal-plan-cell"><span>Take Profit</span><strong class="value-green">{escape(take_profit_value)}<small>{escape(tp_pct_tag)}</small></strong></div>
            <div class="signal-plan-cell"><span>Stop Loss</span><strong class="value-red">{escape(stop_loss_value)}<small>{escape(sl_pct_tag)}</small></strong></div>
            <div class="signal-plan-cell">
              <span class="metric-label-with-action"><span>Entry Status</span>{entry_expl}</span>
              <strong class="{status_class}">{escape(entry_status)}</strong>
            </div>
          </div>
          {rr_bar_html}"""
    else:
        plan_html = f"""
          <div class="signal-standby-bar">
            <div class="signal-standby-item">
              <span>Trade Plan</span>
              <strong class="value-muted">Standby — no active target or stop</strong>
            </div>
            <div class="signal-standby-item">
              <span class="metric-label-with-action"><span>Entry Status</span>{entry_expl}</span>
              <strong class="{status_class}">{escape(entry_status)}</strong>
            </div>
          </div>"""

    return f"""
        <div class="signal-hero-card {state_cls}">
          <div class="signal-hero-top">
            <div class="signal-hero-status">
              <span class="signal-status-pill"><span class="signal-pill-dot" aria-hidden="true"></span>{escape(pill_label)}</span>{summary_html}
            </div>
            <div class="signal-hero-price">
              <span class="signal-price-label">BTC / USDT · SPOT</span>
              <strong class="signal-price-value">{escape(price_value)}</strong>
            </div>
          </div>
          {plan_html}
          <div class="signal-meta-footer">
            <div class="signal-meta-times">
              <span>Updated: <strong>{updated_time}</strong></span>
            </div>
            <div class="signal-meta-links">
              <a class="signal-cta-chart" href="../chart_spot/">Open Live Chart →</a>
              <a class="panel-note-link" href="../portfolio/">Portfolio →</a>
              <a class="panel-note-link" href="../strategy_edge/">Strategy Edge →</a>
            </div>
          </div>
        </div>"""


def render_strategy_snapshot(payload: dict[str, Any]) -> str:
    items = payload.get("strategy_snapshot_items") or []
    parts: list[str] = []
    for item in items:
        label = str(item.get("label", "—"))
        value_html = strong(item.get("value", "—"), kind=str(item.get("kind") or "generic"))
        label_html = f"<span>{escape(label)}</span>"
        parts.append(f'<div class="metric-card">{label_html}{value_html}</div>')
    return "".join(parts)


def render_portfolio_snapshot(payload: dict[str, Any]) -> str:
    items = payload.get("portfolio_snapshot_items") or []
    return "".join(
        f'<div class="metric-card"><span>{escape(item.get("label", "—"))}</span>{strong(item.get("value", "—"), kind=str(item.get("kind") or "generic"))}</div>'
        for item in items
    )
