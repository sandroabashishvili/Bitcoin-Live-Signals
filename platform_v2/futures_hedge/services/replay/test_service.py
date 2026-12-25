"""Regression tests for Futures Hedge replay timeline handling."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from platform_v2.futures_hedge.services.replay.service import FuturesHedgeReplayService


class FuturesHedgeReplayTimelineTests(unittest.TestCase):
    def test_zero_price_reset_point_is_not_kept_as_latest_market_snapshot(self) -> None:
        stored_points = [
            {
                "point_type": "cycle_snapshot",
                "timestamp_ms": 2000,
                "mark_price": 0.0,
                "hedge_entries_accepted": 0,
            },
            {
                "point_type": "cycle_snapshot",
                "timestamp_ms": 1000,
                "mark_price": 62000.0,
                "hedge_entries_accepted": 1,
            },
        ]
        current_point = {
            "point_type": "cycle_snapshot",
            "timestamp_ms": 1000,
            "mark_price": 62000.0,
            "hedge_entries_accepted": 1,
        }

        with patch(
            "platform_v2.futures_hedge.services.replay.service.load_hedge_family_rows_all",
            return_value=stored_points,
        ):
            merged = FuturesHedgeReplayService()._merged_cycle_equity_points(current_point)

        self.assertEqual([1000], [row["timestamp_ms"] for row in merged])
        self.assertEqual(1, merged[-1]["hedge_entries_accepted"])

    def test_max_30_positions_cap_and_profit_vault_skimming(self) -> None:
        from platform_v2.futures_hedge.config import FuturesHedgeProfile
        from platform_v2.futures_hedge.services.portfolio import HedgeAccount, HedgeEntry

        profile = FuturesHedgeProfile(
            starting_capital_usdt=3000.0,
            position_margin_usdt=100.0,
            leverage=5,
            max_total_positions=30,
            profit_vault_cap_usdt=3000.0,
        )
        account = HedgeAccount(profile=profile)
        for i in range(30):
            account.add_entry(
                HedgeEntry(
                    source_position_id=f"FUT-{i+1:06d}",
                    timestamp_ms=1000 + i,
                    time_readable="2026-12-25 00:00:00Z",
                    side="LONG",
                    entry_price=50000.0,
                    margin_usdt=100.0,
                    notional_usdt=500.0,
                    quantity=500.0 / 50000.0,
                    entry_fee_usdt=0.25,
                )
            )
        self.assertTrue(account.at_position_cap())
        # Price rose +4% -> significant profit should be skimmed to vault, keeping working cash at 3000
        account.reset(
            mark_price=52000.0,
            timestamp_ms=2000,
            time_readable="2026-12-25 01:00:00Z",
            reason="max_positions_cap",
        )
        self.assertEqual(3000.0, round(account.cash_usdt, 2))
        self.assertGreater(account.vault_usdt, 500.0)
        self.assertEqual("max_positions_cap", account.reset_events[-1]["reason"])
        self.assertEqual(0, account.total_open_positions)

        # Next losing reset must NOT withdraw from vault
        vault_before = account.vault_usdt
        account.add_entry(
            HedgeEntry(
                source_position_id="FUT-000031",
                timestamp_ms=3000,
                time_readable="2026-12-25 02:00:00Z",
                side="LONG",
                entry_price=52000.0,
                margin_usdt=100.0,
                notional_usdt=500.0,
                quantity=500.0 / 52000.0,
                entry_fee_usdt=0.25,
            )
        )
        account.reset(
            mark_price=50000.0,
            timestamp_ms=4000,
            time_readable="2026-12-25 03:00:00Z",
            reason="capital_required_before_next_entry",
        )
        self.assertEqual(vault_before, account.vault_usdt)
        self.assertLess(account.cash_usdt, 3000.0)
        snap = account.snapshot(mark_price=50000.0)
        self.assertEqual(round(snap["equity_usdt"] + snap["vault_usdt"], 2), snap["total_equity_usdt"])

    def test_incremental_stateful_processing_matches_full_replay(self) -> None:
        from platform_v2.futures_hedge.config import FuturesHedgeProfile

        profile = FuturesHedgeProfile(
            starting_capital_usdt=3000.0,
            position_margin_usdt=100.0,
            leverage=5,
            max_total_positions=3,
            profit_vault_cap_usdt=3000.0,
        )
        all_triggers = [
            {"event": "OPENED", "position_id": "FUT-1", "side": "LONG", "timestamp_ms": 1000, "time_readable": "t1", "entry_price": 50000.0},
            {"event": "OPENED", "position_id": "FUT-2", "side": "LONG", "timestamp_ms": 2000, "time_readable": "t2", "entry_price": 51000.0},
            {"event": "OPENED", "position_id": "FUT-3", "side": "SHORT", "timestamp_ms": 3000, "time_readable": "t3", "entry_price": 52000.0},
            {"event": "OPENED", "position_id": "FUT-4", "side": "LONG", "timestamp_ms": 4000, "time_readable": "t4", "entry_price": 53000.0},
            {"event": "OPENED", "position_id": "FUT-5", "side": "SHORT", "timestamp_ms": 5000, "time_readable": "t5", "entry_price": 52500.0},
        ]

        # Full replay baseline
        with (
            patch("platform_v2.futures_hedge.services.replay.service.read_runtime_state", return_value=None),
            patch("platform_v2.futures_hedge.services.replay.service.load_futures_family_rows_all", return_value=all_triggers),
            patch("platform_v2.futures_hedge.services.replay.service.load_hedge_family_rows_all", return_value=[]),
            patch.object(FuturesHedgeReplayService, "_load_candles", return_value=[{"close": 52500.0, "timestamp_ms": 5000}]),
        ):
            full_report = FuturesHedgeReplayService(profile=profile).build_report(force_full_replay=True)

        # Incremental run: first 3 triggers -> save state -> all 5 triggers (should only process FUT-4 & FUT-5)
        with (
            patch("platform_v2.futures_hedge.services.replay.service.read_runtime_state", return_value=None),
            patch("platform_v2.futures_hedge.services.replay.service.load_futures_family_rows_all", return_value=all_triggers[:3]),
            patch("platform_v2.futures_hedge.services.replay.service.load_hedge_family_rows_all", return_value=[]),
            patch.object(FuturesHedgeReplayService, "_load_candles", return_value=[{"close": 52000.0, "timestamp_ms": 3000}]),
        ):
            step1 = FuturesHedgeReplayService(profile=profile).build_report()

        stored_by_family = {
            "hedge_entries": step1["accepted_entries"],
            "hedge_basket_snapshots": step1["basket_snapshots"],
            "hedge_reset_events": step1["reset_events"],
            "hedge_equity_timeline": step1["equity_points"],
        }
        with (
            patch("platform_v2.futures_hedge.services.replay.service.read_runtime_state", return_value=step1["_engine_state"]),
            patch("platform_v2.futures_hedge.services.replay.service.load_futures_family_rows_all", return_value=all_triggers),
            patch("platform_v2.futures_hedge.services.replay.service.load_hedge_family_rows_all", side_effect=lambda fam: stored_by_family.get(fam, [])),
            patch.object(FuturesHedgeReplayService, "_load_candles", return_value=[{"close": 52500.0, "timestamp_ms": 5000}]),
        ):
            step2 = FuturesHedgeReplayService(profile=profile).build_report()

        self.assertTrue(step2["_incremental_mode"])
        self.assertEqual(2, step2["_new_events_processed"])
        self.assertEqual(full_report["final_snapshot"]["total_equity_usdt"], step2["final_snapshot"]["total_equity_usdt"])
        self.assertEqual(full_report["final_snapshot"]["vault_usdt"], step2["final_snapshot"]["vault_usdt"])
        self.assertEqual(full_report["final_snapshot"]["cash_usdt"], step2["final_snapshot"]["cash_usdt"])
        self.assertEqual(full_report["final_snapshot"]["reset_count"], step2["final_snapshot"]["reset_count"])
        self.assertEqual(len(full_report["accepted_entries"]), len(step2["accepted_entries"]))


if __name__ == "__main__":
    unittest.main()
