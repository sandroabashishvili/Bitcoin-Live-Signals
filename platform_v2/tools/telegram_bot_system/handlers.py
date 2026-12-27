from __future__ import annotations

from typing import Any, Callable

from platform_v2.spot.config import settings

from .message_builder import (
    FUTURES_CHART_URL,
    SPOT_CHART_URL,
    build_access_denied_reply,
    build_admin_only_reply,
    build_admin_subscriber_event,
    build_help_reply,
    build_main_menu_markup,
    build_settings_markup,
    build_start_reply,
    build_status_reply,
    build_stop_reply,
    build_view_markup,
)
from .notifier import (
    answer_callback_query,
    clear_reply_keyboard,
    edit_message_text,
    notify_admins,
    send_message,
)
from .runtime_snapshot import (
    build_capital_snapshot_reply,
    build_futures_reply,
    build_health_reply,
    build_hedge_reply,
    build_open_positions_reply,
    build_recent_trades_reply,
    build_signal_reply,
    build_spot_reply,
    build_subscribers_reply,
    build_summary_reply,
)
from .subscribers import (
    deactivate_subscriber,
    get_alert_prefs,
    get_subscriber,
    list_subscribers,
    toggle_alert_pref,
    upsert_subscriber,
)


def _is_active(chat_id: int) -> bool:
    row = get_subscriber(chat_id)
    return bool(row and row.get("status") == "active")


def _is_admin(chat_id: int) -> bool:
    admins = getattr(settings, "TELEGRAM_ADMIN_CHAT_IDS", frozenset())
    return chat_id in admins


def _is_allowed(chat_id: int) -> bool:
    if _is_admin(chat_id):
        return True
    allowlist = getattr(settings, "TELEGRAM_ALLOWED_CHAT_IDS", frozenset())
    return not allowlist or chat_id in allowlist


def _can_view_details(chat_id: int) -> bool:
    return _is_allowed(chat_id) and (_is_active(chat_id) or _is_admin(chat_id))


def _subscriber_counts() -> tuple[int, int]:
    rows = list_subscribers()
    active = sum(1 for row in rows if row.get("status") == "active")
    return active, len(rows)


def _build_settings_text(chat_id: int) -> str:
    active = _is_active(chat_id)
    prefs = get_alert_prefs(chat_id)
    status_line = "🔔 Alerts: <b>Active</b>" if active else "🔕 Alerts: <b>Paused</b>"
    return (
        "<b>⚙️ Alert Preferences</b>\n\n"
        f"{status_line}\n"
        "Tap a channel below to toggle notifications:\n"
        f"• Spot: <b>{'ON' if prefs.get('spot', True) else 'OFF'}</b>\n"
        f"• Futures: <b>{'ON' if prefs.get('futures', True) else 'OFF'}</b>\n"
        f"• Hedge: <b>{'ON' if prefs.get('hedge', True) else 'OFF'}</b>"
    )


def handle_start(chat_id: int, *, username: str | None, first_name: str | None) -> bool:
    if not _is_allowed(chat_id):
        return send_message(chat_id, build_access_denied_reply())
    prev = get_subscriber(chat_id)
    was_active = bool(prev and prev.get("status") == "active")
    upsert_subscriber(chat_id, username=username, first_name=first_name)
    if not was_active:
        active_count, total_count = _subscriber_counts()
        notify_admins(
            build_admin_subscriber_event(
                action="started",
                chat_id=chat_id,
                username=username,
                first_name=first_name,
                active_count=active_count,
                total_count=total_count,
            ),
            exclude_chat_id=chat_id,
        )
    clear_reply_keyboard(chat_id)
    return send_message(
        chat_id,
        build_start_reply(),
        reply_markup=build_main_menu_markup(active=True, is_admin=_is_admin(chat_id)),
    )


def handle_stop(chat_id: int) -> bool:
    if not _is_allowed(chat_id):
        return send_message(chat_id, build_access_denied_reply())
    row = get_subscriber(chat_id)
    changed = deactivate_subscriber(chat_id)
    if changed:
        active_count, total_count = _subscriber_counts()
        notify_admins(
            build_admin_subscriber_event(
                action="stopped",
                chat_id=chat_id,
                username=row.get("username") if row else None,
                first_name=row.get("first_name") if row else None,
                active_count=active_count,
                total_count=total_count,
            ),
            exclude_chat_id=chat_id,
        )
    return send_message(
        chat_id,
        build_stop_reply(),
        reply_markup=build_main_menu_markup(active=False, is_admin=_is_admin(chat_id)),
    )


def handle_status(chat_id: int) -> bool:
    if not _is_allowed(chat_id):
        return send_message(chat_id, build_access_denied_reply())
    active = _is_active(chat_id)
    return send_message(
        chat_id,
        build_status_reply(active=active, prefs=get_alert_prefs(chat_id)),
        reply_markup=build_main_menu_markup(active=active, is_admin=_is_admin(chat_id)),
    )


def handle_help(chat_id: int) -> bool:
    if not _is_allowed(chat_id):
        return send_message(chat_id, build_access_denied_reply())
    is_admin = _is_admin(chat_id)
    return send_message(
        chat_id,
        build_help_reply(is_admin=is_admin),
        reply_markup=build_main_menu_markup(active=_is_active(chat_id), is_admin=is_admin),
    )


def handle_settings(chat_id: int) -> bool:
    if not _is_allowed(chat_id):
        return send_message(chat_id, build_access_denied_reply())
    return send_message(
        chat_id,
        _build_settings_text(chat_id),
        reply_markup=build_settings_markup(prefs=get_alert_prefs(chat_id), active=_is_active(chat_id)),
    )


def _handle_view(
    chat_id: int,
    builder: Callable[[], str],
    *,
    refresh_action: str,
    chart_url: str | None = None,
) -> bool:
    if not _can_view_details(chat_id):
        return send_message(chat_id, build_access_denied_reply())
    return send_message(
        chat_id,
        builder(),
        reply_markup=build_view_markup(
            refresh_action=refresh_action,
            chart_url=chart_url,
            is_admin=_is_admin(chat_id),
        ),
    )


def handle_signal(chat_id: int) -> bool:
    return _handle_view(
        chat_id,
        build_signal_reply,
        refresh_action="menu:signal",
        chart_url=FUTURES_CHART_URL,
    )


def handle_recent(chat_id: int) -> bool:
    return _handle_view(
        chat_id,
        build_recent_trades_reply,
        refresh_action="menu:recent",
        chart_url=FUTURES_CHART_URL,
    )


def handle_capital(chat_id: int) -> bool:
    return _handle_view(chat_id, build_capital_snapshot_reply, refresh_action="menu:capital")


def handle_summary(chat_id: int) -> bool:
    return _handle_view(
        chat_id,
        build_summary_reply,
        refresh_action="menu:summary",
        chart_url=FUTURES_CHART_URL,
    )


def handle_positions(chat_id: int) -> bool:
    return _handle_view(
        chat_id,
        build_open_positions_reply,
        refresh_action="menu:positions",
        chart_url=FUTURES_CHART_URL,
    )


def handle_spot(chat_id: int) -> bool:
    return _handle_view(
        chat_id,
        build_spot_reply,
        refresh_action="menu:spot",
        chart_url=SPOT_CHART_URL,
    )


def handle_futures(chat_id: int) -> bool:
    return _handle_view(
        chat_id,
        build_futures_reply,
        refresh_action="menu:futures",
        chart_url=FUTURES_CHART_URL,
    )


def handle_hedge(chat_id: int) -> bool:
    return _handle_view(chat_id, build_hedge_reply, refresh_action="menu:hedge")


def handle_health(chat_id: int) -> bool:
    if not _is_admin(chat_id):
        return send_message(chat_id, build_admin_only_reply())
    return send_message(
        chat_id,
        build_health_reply(),
        reply_markup=build_view_markup(refresh_action="menu:health", is_admin=True),
    )


def handle_subscribers(chat_id: int) -> bool:
    if not _is_admin(chat_id):
        return send_message(chat_id, build_admin_only_reply())
    return send_message(
        chat_id,
        build_subscribers_reply(),
        reply_markup=build_view_markup(refresh_action="menu:subscribers", is_admin=True),
    )


def handle_callback(
    chat_id: int,
    *,
    message_id: int,
    callback_query_id: str,
    data: str,
    username: str | None = None,
    first_name: str | None = None,
) -> bool:
    if not _is_allowed(chat_id):
        answer_callback_query(callback_query_id, "Access denied")
        return True

    is_admin = _is_admin(chat_id)
    action = data.strip()

    if action == "toggle:active":
        if _is_active(chat_id):
            deactivate_subscriber(chat_id)
            answer_callback_query(callback_query_id, "Alerts paused")
            return edit_message_text(
                chat_id,
                message_id,
                build_stop_reply(),
                reply_markup=build_main_menu_markup(active=False, is_admin=is_admin),
            )
        upsert_subscriber(chat_id, username=username, first_name=first_name)
        answer_callback_query(callback_query_id, "Alerts enabled")
        return edit_message_text(
            chat_id,
            message_id,
            build_status_reply(active=True, prefs=get_alert_prefs(chat_id)),
            reply_markup=build_main_menu_markup(active=True, is_admin=is_admin),
        )

    if action.startswith("toggle:"):
        channel = action.split(":", 1)[1]
        prefs = toggle_alert_pref(chat_id, channel)
        state = "ON" if prefs.get(channel, True) else "OFF"
        answer_callback_query(callback_query_id, f"{channel.capitalize()} alerts: {state}")
        return edit_message_text(
            chat_id,
            message_id,
            _build_settings_text(chat_id),
            reply_markup=build_settings_markup(prefs=prefs, active=_is_active(chat_id)),
        )

    if action == "menu:home":
        answer_callback_query(callback_query_id)
        active = _is_active(chat_id)
        return edit_message_text(
            chat_id,
            message_id,
            build_status_reply(active=active, prefs=get_alert_prefs(chat_id)),
            reply_markup=build_main_menu_markup(active=active, is_admin=is_admin),
        )

    if action == "menu:settings":
        answer_callback_query(callback_query_id)
        return edit_message_text(
            chat_id,
            message_id,
            _build_settings_text(chat_id),
            reply_markup=build_settings_markup(prefs=get_alert_prefs(chat_id), active=_is_active(chat_id)),
        )

    if action in {"menu:health", "menu:subscribers"}:
        if not is_admin:
            answer_callback_query(callback_query_id, "Admin only")
            return True
        answer_callback_query(callback_query_id, "Updated")
        text = build_health_reply() if action == "menu:health" else build_subscribers_reply()
        return edit_message_text(
            chat_id,
            message_id,
            text,
            reply_markup=build_view_markup(refresh_action=action, is_admin=True),
        )

    if not _can_view_details(chat_id):
        answer_callback_query(callback_query_id, "Enable alerts with /start first")
        return True

    view_routes: dict[str, tuple[Callable[[], str], str | None]] = {
        "menu:signal": (build_signal_reply, FUTURES_CHART_URL),
        "menu:positions": (build_open_positions_reply, FUTURES_CHART_URL),
        "menu:summary": (build_summary_reply, FUTURES_CHART_URL),
        "menu:recent": (build_recent_trades_reply, FUTURES_CHART_URL),
        "menu:capital": (build_capital_snapshot_reply, None),
        "menu:spot": (build_spot_reply, SPOT_CHART_URL),
        "menu:futures": (build_futures_reply, FUTURES_CHART_URL),
        "menu:hedge": (build_hedge_reply, None),
    }
    route = view_routes.get(action)
    if route is None:
        answer_callback_query(callback_query_id)
        return True

    builder, chart_url = route
    answer_callback_query(callback_query_id, "Updated")
    return edit_message_text(
        chat_id,
        message_id,
        builder(),
        reply_markup=build_view_markup(
            refresh_action=action,
            chart_url=chart_url,
            is_admin=is_admin,
        ),
    )
