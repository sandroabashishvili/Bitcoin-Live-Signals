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


def render_primary_signal(payload: dict[str, Any]) -> str:
    signal = payload["latest_signal"] or {}
    order = payload["latest_order"] or {}
    position = payload.get("latest_position") or {}
    denied_entry = payload.get("latest_denied_entry") or {}
    setup = signal.get("theoretical_setup") or {}
    signal_side = str(signal.get("side") or "NO_SIGNAL").upper()

    execution = position.get("execution") or {}
    is_active = signal_side == "BUY"
    entry_value = _fmt_usd(execution.get("entry_price") or setup.get("entry_price")) if is_active else "—"
    take_profit_value = _fmt_usd(execution.get("take_profit") or setup.get("take_profit")) if is_active else "—"
    stop_loss_value = _fmt_usd(execution.get("stop_loss") or setup.get("stop_loss")) if is_active else "—"
    price_value = _fmt_usd(signal.get("snapshot_price"))

    if order.get("status") == "FILLED":
        entry_status = "Opened"
        status_class = "value-green"
        summary_text = f"Simulated Spot BUY opened at {entry_value} with target {take_profit_value} and stop {stop_loss_value}."
    elif denied_entry:
        entry_status = "Denied"
        status_class = "value-amber"
        summary_text = "BUY signal passed strategy logic, but execution risk rules skipped the entry."
    elif signal_side == "NO_SIGNAL":
        entry_status = "Waiting (Logic Filter)"
        status_class = "value-muted"
        summary_text = "No valid BUY setup on the latest 15m candle close — waiting for the next check."
    else:
        entry_status = "No Action"
        status_class = "value-muted"
        summary_text = "Monitoring live Bitcoin candles every 15 minutes for a verified Spot setup."

    if is_active:
        state_cls = "signal-state-buy"
        pill_label = "BUY SIGNAL"
    else:
        state_cls = "signal-state-standby"
        pill_label = "STANDBY · NO SIGNAL"

    candle_close = escape(position.get("signal_candle_close_time") or signal.get("candle_close_time") or "—")
    decision_time = escape(position.get("decision_time") or signal.get("decision_time") or "—")
    opened_at = position.get("opened_at")
    entry_expl = render_explanation_anchor(key="overview.primary_signal.entry_status", label_html="")

    if is_active:
        plan_html = f"""
          <div class="signal-plan-grid">
            <div class="signal-plan-cell"><span>Execution Entry</span><strong>{escape(entry_value)}</strong></div>
            <div class="signal-plan-cell"><span>Take Profit</span><strong class="value-green">{escape(take_profit_value)}</strong></div>
            <div class="signal-plan-cell"><span>Stop Loss</span><strong class="value-red">{escape(stop_loss_value)}</strong></div>
            <div class="signal-plan-cell">
              <span class="metric-label-with-action"><span>Entry Status</span>{entry_expl}</span>
              <strong class="{status_class}">{escape(entry_status)}</strong>
            </div>
          </div>"""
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

    opened_meta = f'<span>Opened: <strong>{escape(opened_at)}</strong></span>' if opened_at else ""
    return f"""
        <div class="signal-hero-card {state_cls}">
          <div class="signal-hero-top">
            <div class="signal-hero-status">
              <span class="signal-status-pill"><span class="signal-pill-dot" aria-hidden="true"></span>{escape(pill_label)}</span>
              <p class="signal-hero-summary">{escape(summary_text)}</p>
            </div>
            <div class="signal-hero-price">
              <span class="signal-price-label">BTC / USDT</span>
              <strong class="signal-price-value">{escape(price_value)}</strong>
            </div>
          </div>
          {plan_html}
          <div class="signal-meta-footer">
            <div class="signal-meta-times">
              <span>15m Close: <strong>{candle_close}</strong></span>
              <span>Decision: <strong>{decision_time}</strong></span>
              {opened_meta}
            </div>
            <div class="signal-meta-links">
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
