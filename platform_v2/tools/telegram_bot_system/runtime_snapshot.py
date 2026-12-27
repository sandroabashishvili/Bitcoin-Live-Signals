from __future__ import annotations

from datetime import UTC, datetime
from html import escape
from typing import Any

from platform_v2.shared.backend.runtime_store.futures import (
    METRICS_FAMILY as FUTURES_METRICS_FAMILY,
    POSITIONS_FAMILY as FUTURES_POSITIONS_FAMILY,
    SIGNALS_FAMILY as FUTURES_SIGNALS_FAMILY,
    load_family_rows_all as load_futures_rows_all,
    load_latest_document as load_latest_futures_document,
)
from platform_v2.shared.backend.runtime_store.hedge import (
    HEDGE_DAILY_SUMMARIES_FAMILY,
    load_latest_document as load_latest_hedge_document,
)
from platform_v2.shared.backend.runtime_store.spot import (
    METRICS_FAMILY as SPOT_METRICS_FAMILY,
    POSITIONS_FAMILY as SPOT_POSITIONS_FAMILY,
    SIGNALS_FAMILY as SPOT_SIGNALS_FAMILY,
    load_family_rows_all as load_spot_rows_all,
    load_latest_document as load_latest_spot_document,
)
from platform_v2.shared.backend.persistence import read_market_series_safely

from .subscribers import ALERT_CHANNELS, list_subscribers


def _as_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _as_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _money(value: float | None) -> str:
    if value is None:
        return "—"
    return f"${value:,.2f}"


def _pct(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:.2f}%"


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


def _pnl_icon(value: float | None) -> str:
    if value is None or value == 0:
        return "⚪"
    return "🟢" if value > 0 else "🔴"


def _side_icon(side: str) -> str:
    normalized = side.upper()
    if normalized in {"BUY", "LONG"}:
        return "🟢"
    if normalized in {"SELL", "SHORT"}:
        return "🔴"
    return "⚪"


def _h(value: Any) -> str:
    return escape(str(value), quote=False)


def _line_money(label: str, value: float | None, *, signed: bool = False) -> str:
    icon = _pnl_icon(value) if signed else ""
    formatted = _signed_money(value) if signed else _money(value)
    prefix = f"{icon} " if icon else ""
    return f"{label}: <b>{prefix}{formatted}</b>"


def _line_pct(label: str, value: float | None, *, signed: bool = False) -> str:
    icon = _pnl_icon(value) if signed else ""
    formatted = _signed_pct(value) if signed else _pct(value)
    prefix = f"{icon} " if icon else ""
    return f"{label}: <b>{prefix}{formatted}</b>"


def _line_count(label: str, value: int | None) -> str:
    text = "—" if value is None else str(value)
    return f"{label}: <b>{text}</b>"


def _line_text(label: str, value: Any) -> str:
    text = str(value or "—")
    return f"{label}: <b>{_h(text)}</b>"


def _parse_utc_timestamp(value: Any) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    if text.isdigit():
        try:
            ts = int(text)
            if ts > 10**11:
                ts = ts / 1000.0
            return datetime.fromtimestamp(ts, tz=UTC)
        except (ValueError, OSError):
            return None
    normalized = text.replace(" ", "T")
    try:
        parsed = datetime.fromisoformat(normalized.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC)
    except ValueError:
        return None


def _short_utc(value: Any) -> str:
    parsed = _parse_utc_timestamp(value)
    if parsed is not None:
        return parsed.strftime("%Y-%m-%d %H:%M UTC")
    text = str(value or "").strip()
    return text[:16] if text else "—"


def _load_latest_hedge_summary() -> dict[str, Any]:
    payload = load_latest_hedge_document(HEDGE_DAILY_SUMMARIES_FAMILY)
    rows = payload if isinstance(payload, list) else ([payload] if isinstance(payload, dict) else [])
    return rows[-1] if rows else {}


def _load_latest_signal_item(payload: Any) -> dict[str, Any]:
    if isinstance(payload, list) and payload:
        return payload[-1] if isinstance(payload[-1], dict) else {}
    if isinstance(payload, dict):
        return payload
    return {}


def _latest_positions_by_id(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    latest_by_position: dict[str, dict[str, Any]] = {}
    for row in rows:
        position_id = str(row.get("position_id") or "").strip()
        if not position_id:
            continue
        latest_by_position[position_id] = row
    return list(latest_by_position.values())


def _latest_open_positions(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        row
        for row in _latest_positions_by_id(rows)
        if str(row.get("status") or "").upper() == "OPEN"
    ]


def _latest_spot_mark(symbol: str, timeframe: str = "15m") -> float | None:
    rows = read_market_series_safely(
        venue="binance",
        asset_class="crypto",
        market_type="spot",
        dataset="candles",
        symbol=symbol,
        timeframe=timeframe,
    )
    if not rows:
        return None
    return _as_float(rows[-1].get("close"))


def _hedge_total_equity(hedge: dict[str, Any]) -> float | None:
    total = _as_float(hedge.get("total_equity_usdt"))
    if total is not None:
        return total
    working = _as_float(hedge.get("equity_usdt"))
    if working is None:
        return None
    vault = _as_float(hedge.get("vault_usdt")) or 0.0
    return working + vault


def _format_signal_block(label: str, sig: dict[str, Any]) -> str:
    if not sig:
        return f"<b>{_h(label)}</b>\nNo signal snapshot available."
    side = str(sig.get("selected_direction") or sig.get("side") or "NO_SIGNAL").upper()
    setup = sig.get("theoretical_setup") if isinstance(sig.get("theoretical_setup"), dict) else {}
    price = (
        _as_float(sig.get("snapshot_price"))
        or _as_float(sig.get("execution_quote_price"))
        or _as_float(sig.get("signal_reference_price"))
        or _as_float(setup.get("entry_price"))
    )
    score = _as_float(sig.get("score"))
    updated = _short_utc(sig.get("decision_time") or sig.get("candle_close_time"))

    lines = [
        f"{_side_icon(side)} <b>{_h(label)} · {_h(side.replace('_', ' '))}</b>",
        f"Price: <b>{_money(price)}</b>",
        f"Score: <b>{f'{score:.2f}' if score is not None else '—'}</b>",
    ]
    if side in {"BUY", "LONG", "SHORT"}:
        entry = _as_float(setup.get("entry_price")) or price
        tp = _as_float(setup.get("take_profit"))
        sl = _as_float(setup.get("stop_loss"))
        if entry and tp and sl and entry > 0:
            tp_pct = abs((tp - entry) / entry) * 100.0
            sl_pct = abs((sl - entry) / entry) * 100.0
            risk = abs(entry - sl)
            rr = f"1 : {abs(tp - entry) / risk:.2f}" if risk > 0 else "—"
            lines.append(f"TP: <b>{_money(tp)}</b> (+{tp_pct:.2f}%)")
            lines.append(f"SL: <b>{_money(sl)}</b> (-{sl_pct:.2f}%)")
            lines.append(f"R:R: <b>{rr}</b>")
    lines.append(f"Updated: {_h(updated)}")
    return "\n".join(lines)


def _next_signal_time_line() -> str:
    now = datetime.now(tz=UTC)
    next_quarter_min = ((now.minute // 15) + 1) * 15
    if next_quarter_min == 60:
        next_dt = now.replace(minute=0, second=0, microsecond=0)
        from datetime import timedelta
        next_dt = next_dt + timedelta(hours=1)
    else:
        next_dt = now.replace(minute=next_quarter_min, second=0, microsecond=0)
    remaining_sec = max(0, int((next_dt - now).total_seconds()))
    mins, secs = divmod(remaining_sec, 60)
    countdown = f"{mins}m {secs:02d}s" if mins > 0 else f"{secs}s"
    return f"⏱ Next Signal: <b>{next_dt.strftime('%H:%M UTC')}</b> (in {countdown})"


def _format_elapsed_short(value: Any) -> str:
    text = str(value or "").strip()
    if not text or text == "—":
        return "—"
    if "," in text:
        head, tail = text.split(",", 1)
        parts = tail.strip().split(":")
        if len(parts) >= 2:
            return f"{head.strip()}, {parts[0]}:{parts[1]}"
    return text


def build_signal_reply() -> str:
    spot_sig = _load_latest_signal_item(load_latest_spot_document(SPOT_SIGNALS_FAMILY))
    fut_sig = _load_latest_signal_item(load_latest_futures_document(FUTURES_SIGNALS_FAMILY))
    return (
        "<b>⚡ Bitcoin Live Signals · 15m Pulse</b>\n"
        f"{_next_signal_time_line()}\n\n"
        f"{_format_signal_block('Spot', spot_sig)}\n\n"
        f"{_format_signal_block('Futures 5x', fut_sig)}"
    )


def build_recent_trades_reply(limit: int = 5) -> str:
    closed_items: list[tuple[datetime, str]] = []

    for row in _latest_positions_by_id(load_spot_rows_all(SPOT_POSITIONS_FAMILY)):
        if str(row.get("status") or "").upper() != "CLOSED":
            continue
        ts = _parse_utc_timestamp(row.get("closed_at") or row.get("updated_at") or row.get("opened_at"))
        if ts is None:
            continue
        pnl = _as_float(row.get("net_pnl"))
        if pnl is None:
            pnl = _as_float(row.get("pnl"))
        pid = str(row.get("position_id") or "—")
        side = str(row.get("side") or "BUY").upper()
        reason = str(row.get("exit_reason") or row.get("outcome") or "CLOSED").upper().replace("_", " ")
        closed_items.append(
            (
                ts,
                f"{_pnl_icon(pnl)} <b>Spot {_h(pid)}</b> {_h(side)} · {_h(reason)}\n"
                f"    PnL <b>{_signed_money(pnl)}</b> · {ts.strftime('%m-%d %H:%M UTC')}",
            )
        )

    for row in _latest_positions_by_id(load_futures_rows_all(FUTURES_POSITIONS_FAMILY)):
        if str(row.get("status") or "").upper() != "CLOSED":
            continue
        ts = _parse_utc_timestamp(row.get("closed_at") or row.get("time_readable") or row.get("timestamp_ms"))
        if ts is None:
            continue
        pnl = _as_float(row.get("net_pnl"))
        pid = str(row.get("position_id") or "—")
        side = str(row.get("side") or "LONG").upper()
        reason = str(row.get("outcome") or row.get("exit_reason") or "CLOSED").upper().replace("_", " ")
        closed_items.append(
            (
                ts,
                f"{_pnl_icon(pnl)} <b>Futures {_h(pid)}</b> {_h(side)} · {_h(reason)}\n"
                f"    PnL <b>{_signed_money(pnl)}</b> · {ts.strftime('%m-%d %H:%M UTC')}",
            )
        )

    closed_items.sort(key=lambda item: item[0], reverse=True)
    if not closed_items:
        return "<b>🧾 Recent Closed Trades</b>\n\nNo closed trades found."
    body = "\n".join(line for _, line in closed_items[:limit])
    return f"<b>🧾 Last {min(limit, len(closed_items))} Closed Trades</b>\n\n{body}"


def build_capital_snapshot_reply() -> str:
    spot_payload = load_latest_spot_document(SPOT_METRICS_FAMILY)
    futures_payload = load_latest_futures_document(FUTURES_METRICS_FAMILY)
    spot = spot_payload if isinstance(spot_payload, dict) else {}
    futures = futures_payload if isinstance(futures_payload, dict) else {}
    hedge = _load_latest_hedge_summary()

    hedge_equity = _hedge_total_equity(hedge)
    hedge_vault = _as_float(hedge.get("vault_usdt")) or 0.0
    hedge_starting_capital = _as_float(hedge.get("starting_capital_usdt"))
    hedge_net_pnl = None
    if hedge_equity is not None and hedge_starting_capital:
        hedge_net_pnl = hedge_equity - hedge_starting_capital
    return (
        "<b>Bitcoin Live Signals · Capital</b>\n\n"
        "<b>Spot</b>\n"
        f"Equity: <b>{_money(_as_float(spot.get('equity')))}</b>\n"
        f"Available: <b>{_money(_as_float(spot.get('available_balance')))}</b>\n"
        f"Net PnL: <b>{_pnl_icon(_as_float(spot.get('total_net_pnl')))} {_signed_money(_as_float(spot.get('total_net_pnl')))}</b>\n\n"
        "<b>Futures</b>\n"
        f"Equity: <b>{_money(_as_float(futures.get('equity')))}</b>\n"
        f"Available: <b>{_money(_as_float(futures.get('available_balance')))}</b>\n"
        f"Net PnL: <b>{_pnl_icon(_as_float(futures.get('total_net_pnl')))} {_signed_money(_as_float(futures.get('total_net_pnl')))}</b>\n\n"
        "<b>Hedge</b>\n"
        f"Equity: <b>{_money(hedge_equity)}</b>\n"
        f"Vault: <b>{_money(hedge_vault)}</b>\n"
        f"Available: <b>{_money(_as_float(hedge.get('available_capital_usdt')))}</b>\n"
        f"Net PnL: <b>{_pnl_icon(hedge_net_pnl)} {_signed_money(hedge_net_pnl)}</b>"
    )


def _build_system_snapshot_reply(*, title: str, payload: dict[str, Any]) -> str:
    """Format one trading engine without mixing Spot/Futures/Hedge data."""
    return (
        f"<b>{_h(title)}</b>\n"
        f"Updated: <b>{_h(_short_utc(payload.get('datetime') or payload.get('date')))}</b>\n\n"
        f"{_line_money('Starting Capital', _as_float(payload.get('starting_capital')))}\n"
        f"{_line_money('Available Balance', _as_float(payload.get('available_balance')))}\n"
        f"{_line_money('Equity', _as_float(payload.get('equity')))}\n"
        f"{_line_money('Total Net PnL', _as_float(payload.get('total_net_pnl')), signed=True)}\n"
        f"{_line_pct('Net Return %', _as_float(payload.get('net_return_pct')), signed=True)}\n"
        f"{_line_money('Unrealized PnL', _as_float(payload.get('unrealized_pnl')), signed=True)}\n"
        f"{_line_money('Reserved Capital', _as_float(payload.get('reserved_capital')))}\n"
        f"{_line_count('Open Positions', _as_int(payload.get('open_positions')))}\n"
        f"{_line_count('Closed Positions', _as_int(payload.get('closed_positions')))}\n"
        f"{_line_pct('Win Rate', _as_float(payload.get('win_rate')))}"
    )


def build_spot_reply() -> str:
    payload = load_latest_spot_document(SPOT_METRICS_FAMILY)
    return _build_system_snapshot_reply(title="Bitcoin Live Signals · Spot", payload=payload if isinstance(payload, dict) else {})


def build_futures_reply() -> str:
    payload = load_latest_futures_document(FUTURES_METRICS_FAMILY)
    return _build_system_snapshot_reply(title="Bitcoin Live Signals · Futures", payload=payload if isinstance(payload, dict) else {})


def build_hedge_reply() -> str:
    hedge = _load_latest_hedge_summary()
    total_equity = _hedge_total_equity(hedge)
    working_equity = _as_float(hedge.get("equity_usdt"))
    vault = _as_float(hedge.get("vault_usdt")) or 0.0
    starting = _as_float(hedge.get("starting_capital_usdt"))
    pnl = total_equity - starting if total_equity is not None and starting is not None else None
    return (
        "<b>Bitcoin Live Signals · Hedge</b>\n"
        f"Updated: <b>{_h(_short_utc(hedge.get('generated_at') or hedge.get('date')))}</b>\n\n"
        f"{_line_money('Starting Capital', starting)}\n"
        f"{_line_money('Total Equity', total_equity)}\n"
        f"{_line_money('Profit Vault', vault)}\n"
        f"{_line_money('Working Equity', working_equity)}\n"
        f"{_line_money('Available Capital', _as_float(hedge.get('available_capital_usdt')))}\n"
        f"{_line_money('Used Margin', _as_float(hedge.get('used_margin_usdt')))}\n"
        f"{_line_money('Total Net PnL', pnl, signed=True)}\n"
        f"{_line_money('Unrealized PnL', _as_float(hedge.get('unrealized_pnl_usdt')), signed=True)}\n"
        f"{_line_money('Realized PnL', _as_float(hedge.get('realized_pnl_usdt')), signed=True)}\n"
        f"{_line_money('Total Fees', _as_float(hedge.get('total_fees_usdt')))}\n"
        f"{_line_text('Net Exposure', _hedge_exposure_label(hedge))}\n"
        f"{_line_text('Liquidation Risk', hedge.get('liquidation_risk'))}"
    )


def _freshness_line(label: str, ts_raw: Any, *, warn_minutes: int = 20, stale_minutes: int = 45) -> str:
    parsed = _parse_utc_timestamp(ts_raw)
    if parsed is None:
        return f"🔴 {label}: no timestamp"
    age_min = max(0, int((datetime.now(tz=UTC) - parsed).total_seconds() // 60))
    if age_min <= warn_minutes:
        icon, state = "🟢", f"Fresh ({age_min}m ago)"
    elif age_min <= stale_minutes:
        icon, state = "🟡", f"Lagging ({age_min}m ago)"
    else:
        icon, state = "🔴", f"Stale ({age_min}m ago)"
    return f"{icon} <b>{label}</b>: {state} · {parsed.strftime('%H:%M UTC')}"


def build_health_reply() -> str:
    spot = load_latest_spot_document(SPOT_METRICS_FAMILY)
    futures = load_latest_futures_document(FUTURES_METRICS_FAMILY)
    hedge = _load_latest_hedge_summary()
    spot_ts = spot.get("datetime") if isinstance(spot, dict) else None
    fut_ts = futures.get("datetime") if isinstance(futures, dict) else None
    hedge_ts = hedge.get("generated_at") or hedge.get("date") if isinstance(hedge, dict) else None
    subs = list_subscribers()
    active_subs = sum(1 for row in subs if row.get("status") == "active")
    return (
        "<b>🩺 Admin · System Health</b>\n\n"
        f"{_freshness_line('Spot', spot_ts)}\n"
        f"{_freshness_line('Futures', fut_ts)}\n"
        f"{_freshness_line('Hedge', hedge_ts, warn_minutes=60, stale_minutes=180)}\n\n"
        f"Listener: 🟢 active\n"
        f"Subscribers: <b>{active_subs}</b> active / <b>{len(subs)}</b> total"
    )


def build_subscribers_reply() -> str:
    rows = list_subscribers()
    active = sum(1 for r in rows if r.get("status") == "active")
    lines = [
        f"<b>👥 Admin · Subscribers</b> ({active} active / {len(rows)} total)\n",
    ]
    for row in rows[-15:]:
        status_icon = "🟢" if row.get("status") == "active" else "⚪"
        name = str(row.get("first_name") or "Unknown")
        uname = f" (@{row['username']})" if row.get("username") else ""
        cid = row.get("chat_id")
        alerts = row.get("alerts") if isinstance(row.get("alerts"), dict) else {}
        ch = "".join(
            c[0].upper() for c in ALERT_CHANNELS if alerts.get(c, True)
        ) or "—"
        created = str(row.get("created_at") or "")[:10]
        lines.append(
            f"{status_icon} <b>{_h(name)}</b>{_h(uname)} · <code>{cid}</code> · [{ch}] · {created}"
        )
    if len(rows) == 0:
        lines.append("No subscribers yet.")
    return "\n".join(lines)


def build_summary_reply() -> str:
    spot_payload = load_latest_spot_document(SPOT_METRICS_FAMILY)
    futures_payload = load_latest_futures_document(FUTURES_METRICS_FAMILY)
    spot = spot_payload if isinstance(spot_payload, dict) else {}
    futures = futures_payload if isinstance(futures_payload, dict) else {}
    hedge = _load_latest_hedge_summary()

    hedge_equity = _hedge_total_equity(hedge)
    hedge_vault = _as_float(hedge.get("vault_usdt")) or 0.0
    hedge_starting_capital = _as_float(hedge.get("starting_capital_usdt"))
    hedge_net_pnl = None
    hedge_return_pct = None
    if hedge_equity is not None and hedge_starting_capital:
        hedge_net_pnl = hedge_equity - hedge_starting_capital
        hedge_return_pct = hedge_net_pnl / hedge_starting_capital * 100.0

    spot_start = _as_float(spot.get("starting_capital"))
    futures_start = _as_float(futures.get("starting_capital"))
    spot_equity = _as_float(spot.get("equity"))
    futures_equity = _as_float(futures.get("equity"))
    spot_pnl = _as_float(spot.get("total_net_pnl"))
    futures_pnl = _as_float(futures.get("total_net_pnl"))
    spot_ret = _as_float(spot.get("net_return_pct"))
    futures_ret = _as_float(futures.get("net_return_pct"))

    known_starts = [v for v in (spot_start, futures_start, hedge_starting_capital) if v is not None]
    total_invested = sum(known_starts) if known_starts else None
    known_equities = [v for v in (spot_equity, futures_equity, hedge_equity) if v is not None]
    total_equity = sum(known_equities) if known_equities else None
    known_pnls = [v for v in (spot_pnl, futures_pnl, hedge_net_pnl) if v is not None]
    total_pnl = sum(known_pnls) if known_pnls else None
    total_ret = (total_pnl / total_invested * 100.0) if (total_pnl is not None and total_invested) else None

    elapsed_str = _format_elapsed_short(spot.get("elapsed") or futures.get("elapsed"))
    elapsed_line = f"\nElapsed: <b>{_h(elapsed_str)}</b>" if elapsed_str != "—" else ""
    vault_line = f"\nVault: <b>{_money(hedge_vault)}</b>" if hedge_vault > 0 else ""

    return (
        "<b>📊 Bitcoin Live Signals · Summary</b>\n"
        f"Invested: <b>{_money(total_invested)}</b>\n"
        f"Total Equity: <b>{_money(total_equity)}</b>\n"
        f"Total Net PnL: <b>{_pnl_icon(total_pnl)} {_signed_money(total_pnl)} ({_signed_pct(total_ret)})</b>"
        f"{elapsed_line}\n\n"
        "<b>Spot</b>\n"
        f"Invested: <b>{_money(spot_start)}</b>\n"
        f"Equity: <b>{_money(spot_equity)}</b>\n"
        f"Net PnL: <b>{_pnl_icon(spot_pnl)} {_signed_money(spot_pnl)} ({_signed_pct(spot_ret)})</b>\n"
        f"Open: <b>{_h(_as_int(spot.get('open_positions')) or 0)}</b>\n\n"
        "<b>Futures 5x</b>\n"
        f"Invested: <b>{_money(futures_start)}</b>\n"
        f"Equity: <b>{_money(futures_equity)}</b>\n"
        f"Net PnL: <b>{_pnl_icon(futures_pnl)} {_signed_money(futures_pnl)} ({_signed_pct(futures_ret)})</b>\n"
        f"Open: <b>{_h(_as_int(futures.get('open_positions')) or 0)}</b>\n\n"
        "<b>Hedge</b>\n"
        f"Invested: <b>{_money(hedge_starting_capital)}</b>\n"
        f"Equity: <b>{_money(hedge_equity)}</b>"
        f"{vault_line}\n"
        f"Net PnL: <b>{_pnl_icon(hedge_net_pnl)} {_signed_money(hedge_net_pnl)} ({_signed_pct(hedge_return_pct)})</b>\n"
        f"Risk: <b>{_h(hedge.get('liquidation_risk') or '—')}</b>\n"
        f"Exposure: <b>{_h(_hedge_exposure_label(hedge))}</b>"
    )


def _hedge_exposure_label(hedge: dict[str, Any]) -> str:
    side = str(hedge.get("net_exposure_side") or "—").upper()
    amount = _as_float(hedge.get("net_exposure_usdt"))
    if side in {"", "—"}:
        return "—"
    if side == "FLAT":
        return "FLAT"
    return f"{side} {_money(amount)}"


def build_open_positions_reply() -> str:
    spot_rows = _latest_open_positions(load_spot_rows_all(SPOT_POSITIONS_FAMILY))
    futures_rows = _latest_open_positions(load_futures_rows_all(FUTURES_POSITIONS_FAMILY))

    spot_lines: list[str] = []
    for row in spot_rows:
        execution = row.get("execution") if isinstance(row.get("execution"), dict) else {}
        entry = _as_float(execution.get("entry_price"))
        symbol = str(row.get("symbol") or "—")
        side = str(row.get("side") or "—").upper()
        mark = _as_float(row.get("mark_price") or row.get("exit_trigger_price")) or _latest_spot_mark(symbol)
        unreal = _as_float(row.get("unrealized_pnl"))
        position_size = _as_float(execution.get("position_size"))
        tp = _as_float(execution.get("take_profit"))
        sl = _as_float(execution.get("stop_loss"))
        position_id = str(row.get("position_id") or "—")
        spot_lines.append(
            f"{_side_icon(side)} <b>{_h(position_id)} {_h(side)} {_h(symbol)}</b>\n"
            f"Entry: <b>{_money(entry)}</b>\n"
            f"Mark: <b>{_money(mark)}</b>\n"
            f"Unrealized: <b>{_pnl_icon(unreal)} {_signed_money(unreal)}</b>\n"
            f"TP: <b>{_money(tp)}</b>\n"
            f"SL: <b>{_money(sl)}</b>\n"
            f"Size: <b>{_money(position_size)}</b>"
        )
    if not spot_lines:
        spot_lines.append("No open positions.")

    futures_lines: list[str] = []
    for row in futures_rows:
        entry = _as_float(row.get("entry_price"))
        symbol = str(row.get("symbol") or "—")
        side = str(row.get("side") or "—").upper()
        mark = _as_float(row.get("mark_price"))
        notional = _as_float(row.get("notional_usdt")) or _as_float(row.get("margin_usdt"))
        unreal = _as_float(row.get("unrealized_pnl"))
        margin = _as_float(row.get("margin_usdt"))
        roe = _as_float(row.get("roe_pct"))
        position_id = str(row.get("position_id") or "—")
        tp = _as_float(row.get("tp_price"))
        sl = _as_float(row.get("sl_price"))
        futures_lines.append(
            f"{_side_icon(side)} <b>{_h(position_id)} {_h(side)} {_h(symbol)}</b>\n"
            f"Entry: <b>{_money(entry)}</b>\n"
            f"Mark: <b>{_money(mark)}</b>\n"
            f"Unrealized: <b>{_pnl_icon(unreal)} {_signed_money(unreal)}</b>\n"
            f"ROE: <b>{_pnl_icon(roe)} {_signed_pct(roe)}</b>\n"
            f"TP: <b>{_money(tp)}</b>\n"
            f"SL: <b>{_money(sl)}</b>\n"
            f"Margin: <b>{_money(margin)}</b>\n"
            f"Notional: <b>{_money(notional)}</b>"
        )
    if not futures_lines:
        futures_lines.append("No open positions.")

    hedge = _load_latest_hedge_summary()
    long_basket = hedge.get("long_basket") if isinstance(hedge.get("long_basket"), dict) else {}
    short_basket = hedge.get("short_basket") if isinstance(hedge.get("short_basket"), dict) else {}
    hedge_lines = [
        "🟢 <b>LONG Basket</b>\n"
        f"Entries: <b>{_h(long_basket.get('count') or 0)}</b>\n"
        f"Avg Entry: <b>{_money(_as_float(long_basket.get('average_entry_price')))}</b>\n"
        f"Mark: <b>{_money(_as_float(long_basket.get('mark_price')))}</b>\n"
        f"Margin: <b>{_money(_as_float(long_basket.get('margin_usdt')))}</b>\n"
        f"Notional: <b>{_money(_as_float(long_basket.get('notional_usdt')))}</b>\n"
        f"Unrealized: <b>{_pnl_icon(_as_float(long_basket.get('unrealized_pnl')))} {_signed_money(_as_float(long_basket.get('unrealized_pnl')))}</b>\n"
        f"ROE: <b>{_pnl_icon(_as_float(long_basket.get('roe_pct')))} {_signed_pct(_as_float(long_basket.get('roe_pct')))}</b>",
        "🔴 <b>SHORT Basket</b>\n"
        f"Entries: <b>{_h(short_basket.get('count') or 0)}</b>\n"
        f"Avg Entry: <b>{_money(_as_float(short_basket.get('average_entry_price')))}</b>\n"
        f"Mark: <b>{_money(_as_float(short_basket.get('mark_price')))}</b>\n"
        f"Margin: <b>{_money(_as_float(short_basket.get('margin_usdt')))}</b>\n"
        f"Notional: <b>{_money(_as_float(short_basket.get('notional_usdt')))}</b>\n"
        f"Unrealized: <b>{_pnl_icon(_as_float(short_basket.get('unrealized_pnl')))} {_signed_money(_as_float(short_basket.get('unrealized_pnl')))}</b>\n"
        f"ROE: <b>{_pnl_icon(_as_float(short_basket.get('roe_pct')))} {_signed_pct(_as_float(short_basket.get('roe_pct')))}</b>",
    ]

    return (
        "<b>📌 Open Positions</b>\n\n"
        "<b>Spot</b>\n"
        + "\n".join(spot_lines)
        + "\n\n<b>Futures</b>\n"
        + "\n".join(futures_lines)
        + "\n\n<b>Hedge</b>\n"
        + "\n\n".join(hedge_lines)
    )
