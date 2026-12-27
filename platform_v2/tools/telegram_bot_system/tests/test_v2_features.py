from __future__ import annotations

import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from platform_v2.tools.telegram_bot_system import (
    handlers,
    message_builder,
    notifier,
    poller,
    subscribers,
)


class TelegramV2FeatureTests(unittest.TestCase):
    def test_alert_channel_preferences_filter_active_chats(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "subscribers.json"
            subscribers.upsert_subscriber(1001, username="alice", first_name="Alice", path=path)
            subscribers.upsert_subscriber(1002, username="bob", first_name="Bob", path=path)
            subscribers.toggle_alert_pref(1002, "hedge", path=path)

            self.assertEqual(subscribers.list_active_chat_ids(path=path, channel="futures"), [1001, 1002])
            self.assertEqual(subscribers.list_active_chat_ids(path=path, channel="hedge"), [1001])

    def test_admin_commands_reject_non_admin(self) -> None:
        sent: list[tuple[int, str]] = []
        with patch.object(handlers.settings, "TELEGRAM_ADMIN_CHAT_IDS", frozenset({6144050635})), \
             patch.object(handlers, "send_message", side_effect=lambda cid, text, **kw: sent.append((cid, text)) or True):
            handlers.handle_health(7487867006)
            handlers.handle_subscribers(7487867006)

        self.assertEqual(len(sent), 2)
        self.assertIn("restricted to administrators", sent[0][1])
        self.assertIn("restricted to administrators", sent[1][1])

    def test_new_subscriber_notifies_admin_without_self_notify(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "subscribers.json"
            admin_msgs: list[tuple[str, int | None]] = []
            with patch.object(subscribers, "SUBSCRIBERS_PATH", path), \
                 patch.object(handlers, "get_subscriber", side_effect=lambda cid: subscribers.get_subscriber(cid, path=path)), \
                 patch.object(handlers, "upsert_subscriber", side_effect=lambda cid, **kw: subscribers.upsert_subscriber(cid, path=path, **kw)), \
                 patch.object(handlers, "list_subscribers", side_effect=lambda: subscribers.list_subscribers(path=path)), \
                 patch.object(handlers, "send_message", return_value=True), \
                 patch.object(handlers, "notify_admins", side_effect=lambda text, exclude_chat_id=None: admin_msgs.append((text, exclude_chat_id))):
                handlers.handle_start(7487867006, username=None, first_name="Tufayel")

            self.assertEqual(len(admin_msgs), 1)
            self.assertIn("Tufayel", admin_msgs[0][0])
            self.assertEqual(admin_msgs[0][1], 7487867006)

    def test_403_auto_deactivates_subscriber(self) -> None:
        error = urllib.error.HTTPError(
            url="https://api.telegram.org",
            code=403,
            msg="Forbidden",
            hdrs={},
            fp=None,
        )
        deactivated: list[int] = []
        with patch.object(notifier.settings, "TELEGRAM_BOT_ENABLED", True), \
             patch.object(notifier, "_post_form", side_effect=error), \
             patch.object(notifier, "deactivate_subscriber", side_effect=lambda cid: deactivated.append(cid) or True):
            ok = notifier.send_message(9999, "hello")
        self.assertFalse(ok)
        self.assertEqual(deactivated, [9999])

    def test_signal_opened_and_closed_formatting(self) -> None:
        opened = message_builder.build_signal_opened_message(
            symbol="BTCUSDT",
            timeframe="15m",
            position_id="FUT-000257",
            event_time="2026-12-27 11:01:27Z",
            side="LONG",
            entry=49776.70,
            take_profit=50349.72,
            stop_loss=49494.87,
            score=8.65,
            source_label="Futures",
        )
        self.assertIn("+1.15%", opened)
        self.assertIn("-0.57%", opened)
        self.assertIn("1 : 2.03", opened)

        closed = message_builder.build_position_closed_message(
            symbol="BTCUSDT",
            timeframe="15m",
            position_id="FUT-000257",
            event_time="2026-12-27 12:00:00Z",
            side="LONG",
            outcome="TP HIT",
            exit_price=50349.72,
            net_pnl=12.40,
            source_label="Futures",
        )
        self.assertIn("TAKE PROFIT HIT", closed)
        self.assertIn("+$12.40", closed)

    def test_callback_query_routing_and_rate_limit(self) -> None:
        poller._LAST_USER_EVENT_AT.clear()
        calls: list[str] = []
        update = {
            "update_id": 501,
            "callback_query": {
                "id": "cb-1",
                "data": "menu:signal",
                "from": {"username": "guest", "first_name": "Guest"},
                "message": {"message_id": 77, "chat": {"id": 424242}},
            },
        }
        with patch.object(poller, "handle_callback", side_effect=lambda cid, **kw: calls.append(kw["data"]) or True), \
             patch.object(poller, "answer_callback_query", return_value=True):
            self.assertEqual(poller.handle_update(update), 501)
            # Immediate second tap from non-admin is rate-limited
            self.assertEqual(poller.handle_update(update), 501)
        self.assertEqual(calls, ["menu:signal"])


if __name__ == "__main__":
    unittest.main()
