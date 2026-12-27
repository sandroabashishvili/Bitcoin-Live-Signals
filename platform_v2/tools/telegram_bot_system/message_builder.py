from __future__ import annotations

from datetime import UTC, datetime
from html import escape
from typing import Any


SITE_URL = "https://livetradingsignals.de/"
SPOT_CHART_URL = f"{SITE_URL}spot/dashboard/chart_spot/"
FUTURES_CHART_URL = f"{SITE_URL}futures/dashboard/chart_futures/"
SPOT_SIGNALS_URL = f"{SITE_URL}spot/dashboard/overview_spot/"
FUTURES_SIGNALS_URL = f"{SITE_URL}futures/dashboard/overview_futures/"
HEDGE_URL = f"{SITE_URL}futures_hedge/dashboard/overview_hedge/"


def _short_position_id(position_id: str | None) -> str:
    text = (position_id or "").strip()
    if not text:
        return "—"
    return text


def _h(value: object) -> str:
    return escape(str(value), quote=False)


def _side_icon(side: str) -> str:
    normalized = side.upper()
    if normalized in {"BUY", "LONG"}:
        return "🟢"
    if normalized in {"SELL", "SHORT"}:
        return "🔴"
    return "⚪"


def _pnl_icon(value: float | None) -> str:
    if value is None or value == 0:
        return "⚪"
    return "🟢" if value > 0 else "🔴"


def _money(value: float | None) -> str:
    if value is None:
        return "—"
    return f"${value:,.2f}"


def _signed_money(value: float | None) -> str:
    if value is None:
        return "—"
    if value > 0:
        return f"+${value:,.2f}"
    if value < 0:
        return f"-${abs(value):,.2f}"
    return "$0.00"


def _signed_pct(value: float | None) -> str:
    if value is None:
        return "—"
    sign = "+" if value > 0 else ""
    return f"{sign}{value:.2f}%"


def _pct(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:.2f}%"


def _format_event_time_utc(event_time: str | None) -> str:
    text = (event_time or "").strip()
    if not text:
        return "—"
    if text.isdigit():
        try:
            return datetime.fromtimestamp(int(text) / 1000, tz=UTC).strftime("%Y-%m-%d %H:%M UTC")
        except (ValueError, OSError):
            return text
    normalized = text.replace(" ", "T")
    try:
        parsed = datetime.fromisoformat(normalized.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        else:
            parsed = parsed.astimezone(UTC)
        return parsed.strftime("%Y-%m-%d %H:%M UTC")
    except ValueError:
        return text


def _build_snapshot_block(
    *,
    open_positions: int | None = None,
    active_exposure: float | None = None,
    available_balance: float | None = None,
    equity: float | None = None,
    annualized_return: float | None = None,
    net_return_pct: float | None = None,
    total_net_pnl: float | None = None,
    unrealized_pnl: float | None = None,
    total_positions: int | None = None,
    closed_positions: int | None = None,
    tp_hits: int | None = None,
    sl_hits: int | None = None,
    force_close_events: int | None = None,
) -> str:
    open_text = "—" if open_positions is None else str(open_positions)
    exposure_text = _money(active_exposure)
    available_text = _money(available_balance)
    equity_text = _money(equity)
    net_pnl_text = f"{_pnl_icon(total_net_pnl)} {_signed_money(total_net_pnl)}"
    unrealized_text = f"{_pnl_icon(unrealized_pnl)} {_signed_money(unrealized_pnl)}"
    return (
        "<b>Account</b>\n"
        f"Equity: <b>{equity_text}</b>\n"
        f"Net PnL: <b>{net_pnl_text}</b>\n"
        f"Available: <b>{available_text}</b>\n"
        f"Unrealized: <b>{unrealized_text}</b>\n"
        f"Exposure: <b>{exposure_text}</b>\n"
        f"Open Positions: <b>{open_text}</b>"
    )


def build_start_reply() -> str:
    return (
        "<b>Bitcoin Live Signals</b> · Alerts Enabled\n\n"
        "You will receive real-time 15-minute simulated BTC/USDT trade alerts here.\n"
        "Use the buttons below to inspect live signals, open positions, or customize which alerts you receive.\n\n"
        "<i>Simulated paper-trading alerts for educational purposes only. Not financial advice.</i>\n"
        f'<a href="{SITE_URL}">Website</a> · '
        f'<a href="{SITE_URL}about/">About &amp; Risk</a> · '
        f'<a href="{SITE_URL}privacy/">Privacy</a>'
    )


def build_stop_reply() -> str:
    return (
        "🔕 <b>Alerts Paused</b>\n\n"
        "You will no longer receive trade alerts. Use /start or the button below to resume anytime."
    )


def build_status_reply(*, active: bool, prefs: dict[str, bool] | None = None) -> str:
    if not active:
        return (
            "🔕 <b>Bitcoin Live Signals · Paused</b>\n"
            "Alerts are currently paused. Tap below to resume live 15m alerts.\n"
            f'<a href="{SITE_URL}">livetradingsignals.de</a>'
        )
    prefs_line = ""
    if prefs:
        enabled = [name.capitalize() for name in ("spot", "futures", "hedge") if prefs.get(name, True)]
        channels_text = ", ".join(enabled) if enabled else "None (all muted)"
        prefs_line = f"\nChannels: <b>{_h(channels_text)}</b>"
    return (
        "🔔 <b>Bitcoin Live Signals · Active</b>"
        f"{prefs_line}\n"
        f'<a href="{SITE_URL}">livetradingsignals.de</a>'
    )


def build_help_reply(*, is_admin: bool = False) -> str:
    admin_block = ""
    if is_admin:
        admin_block = (
            "\n\n<b>Admin</b>\n"
            "/health — runtime freshness &amp; listener status\n"
            "/subscribers — subscriber list &amp; preferences"
        )
    return (
        "<b>Bitcoin Live Signals</b> · Commands\n\n"
        "<b>Live Market</b>\n"
        "/signal — latest 15m Spot &amp; Futures signal + MTF\n"
        "/positions — currently open positions\n"
        "/recent — last 5 closed trades\n\n"
        "<b>Accounts</b>\n"
        "/summary — compact Spot/Futures/Hedge overview\n"
        "/spot · /futures · /hedge — detailed account stats\n"
        "/capital — capital comparison\n\n"
        "<b>Alerts</b>\n"
        "/settings — choose Spot / Futures / Hedge alerts\n"
        "/start · /stop · /status — manage subscription"
        f"{admin_block}\n\n"
        f'<a href="{SITE_URL}">livetradingsignals.de</a>'
    )


def build_access_denied_reply() -> str:
    return "⛔ Access is not enabled for this chat. Use /start first or contact the administrator."


def build_admin_only_reply() -> str:
    return "🔒 This command is restricted to administrators."


def build_remove_reply_keyboard() -> dict[str, Any]:
    return {"remove_keyboard": True}


def build_main_menu_markup(*, active: bool = True, is_admin: bool = False) -> dict[str, Any]:
    if not active:
        return {
            "inline_keyboard": [
                [{"text": "🔔 Resume Alerts", "callback_data": "toggle:active"}],
                [{"text": "📈 Live Charts", "url": FUTURES_CHART_URL}],
            ]
        }
    rows: list[list[dict[str, str]]] = [
        [
            {"text": "⚡ Live Signal", "callback_data": "menu:signal"},
            {"text": "📌 Positions", "callback_data": "menu:positions"},
        ],
        [
            {"text": "📊 Summary", "callback_data": "menu:summary"},
            {"text": "🧾 Recent Trades", "callback_data": "menu:recent"},
        ],
        [
            {"text": "⚙️ Alert Settings", "callback_data": "menu:settings"},
            {"text": "📈 Live Chart", "url": FUTURES_CHART_URL},
        ],
    ]
    if is_admin:
        rows.append(
            [
                {"text": "🩺 Health", "callback_data": "menu:health"},
                {"text": "👥 Subscribers", "callback_data": "menu:subscribers"},
            ]
        )
    return {"inline_keyboard": rows}


def build_view_markup(
    *,
    refresh_action: str,
    chart_url: str | None = None,
    is_admin: bool = False,
) -> dict[str, Any]:
    top_row: list[dict[str, str]] = [
        {"text": "🔄 Refresh", "callback_data": refresh_action},
        {"text": "🏠 Menu", "callback_data": "menu:home"},
    ]
    rows: list[list[dict[str, str]]] = [top_row]
    if chart_url:
        rows.append([{"text": "📈 Open Live Chart", "url": chart_url}])
    if is_admin and refresh_action == "menu:health":
        rows.append([{"text": "👥 Subscribers", "callback_data": "menu:subscribers"}])
    return {"inline_keyboard": rows}


def build_settings_markup(*, prefs: dict[str, bool], active: bool) -> dict[str, Any]:
    def _btn(label: str, channel: str) -> dict[str, str]:
        on = bool(prefs.get(channel, True))
        icon = "🟢" if on else "⚪"
        state = "ON" if on else "OFF"
        return {"text": f"{icon} {label}: {state}", "callback_data": f"toggle:{channel}"}

    pause_btn = (
        {"text": "🔕 Pause All Alerts", "callback_data": "toggle:active"}
        if active
        else {"text": "🔔 Resume Alerts", "callback_data": "toggle:active"}
    )
    return {
        "inline_keyboard": [
            [_btn("Spot", "spot"), _btn("Futures", "futures")],
            [_btn("Hedge", "hedge")],
            [pause_btn, {"text": "🏠 Menu", "callback_data": "menu:home"}],
        ]
    }


def build_trade_alert_markup(source_label: str) -> dict[str, Any]:
    normalized = source_label.strip().lower()
    if "spot" in normalized:
        chart_url = SPOT_CHART_URL
        signals_url = SPOT_SIGNALS_URL
    elif "hedge" in normalized:
        chart_url = FUTURES_CHART_URL
        signals_url = HEDGE_URL
    else:
        chart_url = FUTURES_CHART_URL
        signals_url = FUTURES_SIGNALS_URL
    return {
        "inline_keyboard": [
            [
                {"text": "📈 Open Live Chart", "url": chart_url},
                {"text": "📊 Signals Page", "url": signals_url},
            ]
        ]
    }


def build_onboarding_markup(*, active: bool) -> dict[str, object]:
    """Backward-compatible alias returning the modern inline main menu."""
    return build_main_menu_markup(active=active, is_admin=False)


def build_admin_subscriber_event(
    *,
    action: str,
    chat_id: int,
    username: str | None,
    first_name: str | None,
    active_count: int,
    total_count: int,
) -> str:
    icon = "👤" if action == "started" else "🔕"
    title = "New / Resumed Subscriber" if action == "started" else "Subscriber Paused Alerts"
    name = (first_name or "Unknown").strip()
    handle = f" (@{username})" if username else ""
    return (
        f"{icon} <b>{title}</b>\n"
        f"User: <b>{_h(name)}</b>{_h(handle)}\n"
        f"Chat ID: <code>{chat_id}</code>\n"
        f"Active: <b>{active_count}</b> / Total: <b>{total_count}</b>"
    )


def build_signal_opened_message(
    *,
    symbol: str,
    timeframe: str,
    position_id: str | None,
    event_time: str | None,
    side: str,
    entry: float,
    take_profit: float,
    stop_loss: float,
    score: float | None = None,
    open_positions: int | None = None,
    active_exposure: float | None = None,
    available_balance: float | None = None,
    equity: float | None = None,
    annualized_return: float | None = None,
    net_return_pct: float | None = None,
    total_net_pnl: float | None = None,
    unrealized_pnl: float | None = None,
    total_positions: int | None = None,
    closed_positions: int | None = None,
    tp_hits: int | None = None,
    sl_hits: int | None = None,
    force_close_events: int | None = None,
    source_label: str = "Spot",
    hedge_context: str | None = None,
) -> str:
    score_text = "—" if score is None else f"{score:.2f}"
    hedge_block = f"\n\n{hedge_context}" if hedge_context else ""

    tp_pct_str = ""
    sl_pct_str = ""
    rr_str = "—"
    if entry > 0:
        tp_pct = abs((take_profit - entry) / entry) * 100.0
        sl_pct = abs((stop_loss - entry) / entry) * 100.0
        tp_pct_str = f" (+{tp_pct:.2f}%)"
        sl_pct_str = f" (-{sl_pct:.2f}%)"
        risk = abs(entry - stop_loss)
        reward = abs(take_profit - entry)
        if risk > 0:
            rr_str = f"1 : {reward / risk:.2f}"

    snapshot_text = _build_snapshot_block(
        open_positions=open_positions,
        active_exposure=active_exposure,
        available_balance=available_balance,
        equity=equity,
        annualized_return=annualized_return,
        net_return_pct=net_return_pct,
        total_net_pnl=total_net_pnl,
        unrealized_pnl=unrealized_pnl,
        total_positions=total_positions,
        closed_positions=closed_positions,
        tp_hits=tp_hits,
        sl_hits=sl_hits,
        force_close_events=force_close_events,
    )

    return (
        f"{_side_icon(side)} <b>{_h(source_label)} {_h(side)} · OPENED</b>\n"
        f"{_h(symbol)} · {_h(timeframe)} · {_h(_short_position_id(position_id))}\n"
        f"{_format_event_time_utc(event_time)}\n\n"
        "<b>Trade Plan</b>\n"
        f"Entry: <b>${entry:,.2f}</b>\n"
        f"TP: <b>${take_profit:,.2f}</b>{tp_pct_str}\n"
        f"SL: <b>${stop_loss:,.2f}</b>{sl_pct_str}\n"
        f"R:R: <b>{rr_str}</b>\n"
        f"Score: <b>{score_text}</b>"
        f"{hedge_block}\n\n"
        f"{snapshot_text}"
    )


def build_position_closed_message(
    *,
    symbol: str,
    timeframe: str,
    position_id: str | None,
    event_time: str | None,
    side: str,
    outcome: str,
    exit_price: float | None = None,
    net_pnl: float | None = None,
    exit_check_timeframe: str | None = None,
    open_positions: int | None = None,
    active_exposure: float | None = None,
    available_balance: float | None = None,
    equity: float | None = None,
    annualized_return: float | None = None,
    net_return_pct: float | None = None,
    total_net_pnl: float | None = None,
    unrealized_pnl: float | None = None,
    total_positions: int | None = None,
    closed_positions: int | None = None,
    tp_hits: int | None = None,
    sl_hits: int | None = None,
    force_close_events: int | None = None,
    source_label: str = "Spot",
) -> str:
    exit_text = "—" if exit_price is None else f"${exit_price:,.2f}"
    snapshot_text = _build_snapshot_block(
        open_positions=open_positions,
        active_exposure=active_exposure,
        available_balance=available_balance,
        equity=equity,
        annualized_return=annualized_return,
        net_return_pct=net_return_pct,
        total_net_pnl=total_net_pnl,
        unrealized_pnl=unrealized_pnl,
        total_positions=total_positions,
        closed_positions=closed_positions,
        tp_hits=tp_hits,
        sl_hits=sl_hits,
        force_close_events=force_close_events,
    )

    normalized_outcome = outcome.strip().upper().replace(" ", "_")
    outcome_label = {
        "TP_HIT": "TAKE PROFIT HIT",
        "SL_HIT": "STOP LOSS HIT",
        "PROFIT_LOCK_HIT": "PROFIT LOCK HIT",
        "FORCE_CLOSE": "FORCE CLOSED",
    }.get(normalized_outcome, outcome.replace("_", " ").upper())
    return (
        f"{_pnl_icon(net_pnl)} <b>{_h(source_label)} {_h(side)} · CLOSED</b>\n"
        f"{_h(symbol)} · {_h(timeframe)} · {_h(_short_position_id(position_id))}\n"
        f"{_format_event_time_utc(event_time)}\n\n"
        f"<b>Result</b>\n"
        f"Outcome: <b>{_h(outcome_label)}</b>\n"
        f"Exit: <b>{exit_text}</b>\n"
        f"Net PnL: <b>{_pnl_icon(net_pnl)} {_signed_money(net_pnl)}</b>\n\n"
        f"{snapshot_text}"
    )


def build_hedge_reset_message(
    *,
    reset_id: int,
    event_time: str | None,
    reason: str,
    mark_price: float | None,
    net_pnl: float | None,
    equity_before_reset: float | None,
    cash_after_reset: float | None,
) -> str:
    mark_text = "—" if mark_price is None else f"${mark_price:,.2f}"
    return (
        "♻️ <b>Hedge Basket Reset</b>\n"
        f"Reset #{reset_id} · {_format_event_time_utc(event_time)}\n\n"
        f"Reason: {_h(reason.replace('_', ' '))}\n"
        f"Mark: {mark_text}\n"
        f"Net PnL: {_pnl_icon(net_pnl)} {_signed_money(net_pnl)}\n"
        f"Equity before: {_money(equity_before_reset)}\n"
        f"Cash after: {_money(cash_after_reset)}"
    )


def build_hedge_risk_change_message(
    *,
    previous_risk: str,
    current_risk: str,
    worst_basket_roe_pct: float | None,
    margin_used_pct: float | None,
    net_exposure_side: str,
    net_exposure_usdt: float | None,
) -> str:
    risk_icon = {
        "LOW": "🟢",
        "ELEVATED": "🟡",
        "MEDIUM": "🟠",
        "HIGH": "🔴",
    }.get(current_risk.upper(), "⚪")
    return (
        f"{risk_icon} <b>Hedge Risk Changed</b>\n"
        f"{_h(previous_risk)} → <b>{_h(current_risk)}</b>\n\n"
        f"Worst basket ROE: {_signed_pct(worst_basket_roe_pct)}\n"
        f"Margin used: {_pct(margin_used_pct)}\n"
        f"Net exposure: {_h(net_exposure_side)} {_money(net_exposure_usdt)}"
    )
