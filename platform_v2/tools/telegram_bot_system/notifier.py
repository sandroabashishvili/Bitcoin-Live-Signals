from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from platform_v2.spot.config import settings
from platform_v2.shared.runtime_warnings import warn_runtime_fallback

from .subscribers import deactivate_subscriber, list_active_chat_ids


def _bot_api_url(method: str) -> str:
    token = settings.TELEGRAM_BOT_TOKEN.strip()
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is empty.")
    return f"https://api.telegram.org/bot{token}/{method}"


def _post_form(method: str, payload: dict[str, Any]) -> dict[str, Any]:
    body = urllib.parse.urlencode(payload).encode("utf-8")
    request = urllib.request.Request(_bot_api_url(method), data=body, method="POST")
    with urllib.request.urlopen(request, timeout=20) as response:
        raw = response.read().decode("utf-8")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise RuntimeError("Telegram API returned a non-dict payload.")
    return data


def _handle_send_error(chat_id: int, exc: BaseException, operation: str) -> None:
    if isinstance(exc, urllib.error.HTTPError) and exc.code == 403:
        deactivate_subscriber(chat_id)
        return
    warn_runtime_fallback(
        scope="telegram_bot_notifier",
        operation=operation,
        error=exc,
        fallback="return_false",
        extra={"chat_id": chat_id},
    )


def send_message(chat_id: int, text: str, *, reply_markup: dict[str, Any] | None = None) -> bool:
    if not settings.TELEGRAM_BOT_ENABLED:
        return False
    payload: dict[str, str] = {
        "chat_id": str(chat_id),
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": "true",
    }
    if reply_markup is not None:
        payload["reply_markup"] = json.dumps(reply_markup, ensure_ascii=False)
    try:
        data = _post_form("sendMessage", payload)
    except (OSError, ValueError, urllib.error.URLError) as exc:
        _handle_send_error(chat_id, exc, "send_message")
        return False
    return bool(data.get("ok"))


def edit_message_text(
    chat_id: int,
    message_id: int,
    text: str,
    *,
    reply_markup: dict[str, Any] | None = None,
) -> bool:
    if not settings.TELEGRAM_BOT_ENABLED:
        return False
    payload: dict[str, str] = {
        "chat_id": str(chat_id),
        "message_id": str(message_id),
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": "true",
    }
    if reply_markup is not None:
        payload["reply_markup"] = json.dumps(reply_markup, ensure_ascii=False)
    try:
        data = _post_form("editMessageText", payload)
    except urllib.error.HTTPError as exc:
        # "message is not modified" (400) is harmless on rapid Refresh clicks.
        if exc.code == 400:
            return True
        _handle_send_error(chat_id, exc, "edit_message_text")
        return False
    except (OSError, ValueError, urllib.error.URLError) as exc:
        _handle_send_error(chat_id, exc, "edit_message_text")
        return False
    return bool(data.get("ok"))


def answer_callback_query(callback_query_id: str, text: str | None = None) -> bool:
    if not settings.TELEGRAM_BOT_ENABLED:
        return False
    payload: dict[str, str] = {"callback_query_id": callback_query_id}
    if text:
        payload["text"] = text
    try:
        data = _post_form("answerCallbackQuery", payload)
    except (OSError, ValueError, urllib.error.URLError):
        return False
    return bool(data.get("ok"))


def clear_reply_keyboard(chat_id: int) -> None:
    """Silently remove any legacy reply keyboard cached in the user's chat."""
    if not settings.TELEGRAM_BOT_ENABLED:
        return
    try:
        data = _post_form(
            "sendMessage",
            {
                "chat_id": str(chat_id),
                "text": "⚡",
                "disable_notification": "true",
                "reply_markup": json.dumps({"remove_keyboard": True}),
            },
        )
        msg_id = (data.get("result") or {}).get("message_id")
        if isinstance(msg_id, int):
            _post_form("deleteMessage", {"chat_id": str(chat_id), "message_id": str(msg_id)})
    except (OSError, ValueError, urllib.error.URLError):
        return


def set_my_commands(commands: list[dict[str, str]]) -> bool:
    if not settings.TELEGRAM_BOT_ENABLED:
        return False
    try:
        data = _post_form(
            "setMyCommands",
            {
                "commands": json.dumps(commands, ensure_ascii=False),
            },
        )
    except (OSError, ValueError, urllib.error.URLError) as exc:
        warn_runtime_fallback(
            scope="telegram_bot_notifier",
            operation="set_my_commands",
            error=exc,
            fallback="return_false",
            extra={"command_count": len(commands)},
        )
        return False
    return bool(data.get("ok"))


def broadcast_message(
    text: str,
    *,
    channel: str | None = None,
    reply_markup: dict[str, Any] | None = None,
) -> dict[str, int]:
    sent = 0
    failed = 0
    for chat_id in list_active_chat_ids(channel=channel):
        if send_message(chat_id, text, reply_markup=reply_markup):
            sent += 1
        else:
            failed += 1
    return {"sent": sent, "failed": failed}


def notify_admins(text: str, *, exclude_chat_id: int | None = None) -> None:
    admin_ids = getattr(settings, "TELEGRAM_ADMIN_CHAT_IDS", frozenset())
    for admin_id in admin_ids:
        if exclude_chat_id is not None and admin_id == exclude_chat_id:
            continue
        send_message(admin_id, text)
