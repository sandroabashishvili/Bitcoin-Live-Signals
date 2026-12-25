"""Tests for daily research_evidence retention prune and summary generation."""
from __future__ import annotations

import json
import sqlite3
import pytest

from platform_v2.shared.backend.research_evidence.health import inspect
from platform_v2.shared.backend.research_evidence.ledger import Ledger
from platform_v2.shared.backend.research_evidence.prune import prune_database


def _seed_db(path):
    ledger = Ledger(path)
    now = 1_800_000_000_000
    old_ts = now - 48 * 3600 * 1000
    new_ts = now - 2 * 3600 * 1000

    # Run + attempts
    ledger.append('research_runs', run_id='r1', system='futures', kind='STARTED', at_ms=old_ts,
                  payload={'release_sha256': 'x', 'config_sha256': 'c', 'activation_close_ms': old_ts,
                           'atomic_simulation': True, 'source_mode': 'WORKING_TREE'})
    ledger.append('cycle_attempt_events', run_id='r1', system='futures', attempt_id='a_old',
                  cycle_key='BTCUSDT:15m:1799827199999', kind='COMMITTED', at_ms=old_ts,
                  payload={'recorder_errors': []})
    ledger.append('cycle_attempt_events', run_id='r1', system='futures', attempt_id='a_new',
                  cycle_key='BTCUSDT:15m:1799992799999', kind='COMMITTED', at_ms=new_ts,
                  payload={'recorder_errors': []})

    # Old blobs (should be pruned)
    old_mae_blob = ledger.blob({'raw': 'old_aggtrades' * 20})
    old_chunk = ledger.blob([{'row': 1}])
    old_rir_blob = ledger.blob({'identity': ['old'], 'chunks': [old_chunk], 'count': 1})
    ledger.append('market_acquisition_events', run_id='r1', system='futures', attempt_id='a_old',
                  cycle_key='BTCUSDT:15m:1799827199999', kind='RESPONSE', at_ms=old_ts,
                  payload={'content_ref': old_mae_blob})
    ledger.append('research_input_revisions', run_id='r1', system='futures', attempt_id='a_old',
                  cycle_key='BTCUSDT:15m:1799827199999', kind='READ', at_ms=old_ts,
                  payload={'ref': old_rir_blob})
    ledger.decision(run_id='r1', system='futures', attempt_id='a_old',
                    cycle_key='BTCUSDT:15m:1799827199999', payload={'sig': 'NO_SIGNAL'},
                    input_refs=[old_rir_blob], available_ms=old_ts)

    # Recent blobs (MUST be kept, including child chunk)
    new_mae_blob = ledger.blob({'raw': 'fresh_aggtrades'})
    new_chunk = ledger.blob([{'row': 2}])
    new_rir_blob = ledger.blob({'identity': ['new'], 'chunks': [new_chunk], 'count': 1})
    ledger.append('market_acquisition_events', run_id='r1', system='futures', attempt_id='a_new',
                  cycle_key='BTCUSDT:15m:1799992799999', kind='RESPONSE', at_ms=new_ts,
                  payload={'content_ref': new_mae_blob})
    ledger.append('research_input_revisions', run_id='r1', system='futures', attempt_id='a_new',
                  cycle_key='BTCUSDT:15m:1799992799999', kind='READ', at_ms=new_ts,
                  payload={'ref': new_rir_blob})
    ledger.decision(run_id='r1', system='futures', attempt_id='a_new',
                    cycle_key='BTCUSDT:15m:1799992799999', payload={'sig': 'LONG'},
                    input_refs=[new_rir_blob], available_ms=new_ts)

    # Also add runtime_rows to verify trading data is untouched & summarized
    with sqlite3.connect(path) as db:
        db.execute('''CREATE TABLE IF NOT EXISTS runtime_rows (
            system TEXT, family TEXT, date_iso TEXT, ordinal INTEGER,
            timestamp_ms INTEGER, entity_id TEXT, symbol TEXT, side TEXT,
            status TEXT, net_pnl REAL, payload_json TEXT)''')
        db.execute(
            'INSERT INTO runtime_rows VALUES (?,?,?,?,?,?,?,?,?,?,?)',
            ('futures', 'futures_metrics', '2026-12-25', 1, new_ts, 'm1', 'BTCUSDT', None, None, 517.34,
             json.dumps({'date': '2026-12-25', 'equity': 3517.34, 'total_net_pnl': 517.34, 'closed_positions': 244})),
        )
        db.commit()

    return ledger, now, {
        'old_mae': old_mae_blob, 'old_chunk': old_chunk, 'old_rir': old_rir_blob,
        'new_mae': new_mae_blob, 'new_chunk': new_chunk, 'new_rir': new_rir_blob,
    }


def test_prune_dry_run_makes_no_changes(tmp_path):
    db_path = tmp_path / 'trading.sqlite3'
    summary_dir = tmp_path / 'summaries'
    _, now, _ = _seed_db(db_path)

    report = prune_database(db_path, summary_dir=summary_dir, keep_hours=24, dry_run=True, now_ms=now)
    assert report['dry_run'] is True
    assert report['pruned']['market_acquisition_events'] == 1
    assert report['pruned']['research_input_revisions'] == 1
    assert report['pruned']['research_blobs'] == 3
    assert not summary_dir.exists()

    with sqlite3.connect(db_path) as db:
        assert db.execute('SELECT COUNT(*) FROM research_blobs').fetchone()[0] == 6


def test_prune_deletes_old_keeps_recent_chunks_and_restores_triggers(tmp_path):
    db_path = tmp_path / 'trading.sqlite3'
    summary_dir = tmp_path / 'summaries'
    ledger, now, shas = _seed_db(db_path)

    report = prune_database(db_path, summary_dir=summary_dir, keep_hours=24, vacuum=True, now_ms=now)
    assert report['vacuumed'] is True
    assert report['pruned']['market_acquisition_events'] == 1
    assert report['pruned']['research_input_revisions'] == 1
    assert report['pruned']['research_blobs'] == 3
    assert report['retained']['research_blobs'] == 3

    # Recent blobs + chunk are intact and verifiable
    assert ledger.load_blob(shas['new_mae']) == {'raw': 'fresh_aggtrades'}
    assert ledger.load_blob(shas['new_rir'])['chunks'] == [shas['new_chunk']]
    assert ledger.load_blob(shas['new_chunk']) == [{'row': 2}]

    # Old blobs removed
    with pytest.raises(ValueError, match='missing input revision'):
        ledger.load_blob(shas['old_mae'])

    # Trading history & decision observations & attempts untouched
    with sqlite3.connect(db_path) as db:
        assert db.execute('SELECT COUNT(*) FROM runtime_rows').fetchone()[0] == 1
        assert db.execute('SELECT COUNT(*) FROM decision_observations').fetchone()[0] == 2
        assert db.execute('SELECT COUNT(*) FROM cycle_attempt_events').fetchone()[0] == 2
        # Append-only triggers restored!
        with pytest.raises(sqlite3.IntegrityError, match='append-only'):
            db.execute('DELETE FROM research_blobs')
        with pytest.raises(sqlite3.IntegrityError, match='append-only'):
            db.execute('DELETE FROM research_input_revisions')
        with pytest.raises(sqlite3.IntegrityError, match='append-only'):
            db.execute('DELETE FROM market_acquisition_events')

    # Summary JSON written cleanly
    latest = json.loads((summary_dir / 'latest.json').read_text(encoding='utf-8'))
    assert latest['trading_summary']['futures']['metrics']['equity'] == 3517.34
    assert latest['trading_summary']['futures']['activity']['committed_cycles_24h'] == 1
    assert (summary_dir / f"{latest['date_utc']}.json").is_file()

    # Health check quick_check remains ok
    health = inspect(db_path)
    assert health['quick_check'] == ['ok']


def test_runtime_start_daily_prune_window(tmp_path):
    from datetime import datetime, timezone
    from platform_v2.tools.runtime_start_system.cli import _should_run_daily_prune

    # Fixed daily quiet window (00:07 UTC) -> should run once
    t_window = datetime(2026, 12, 25, 0, 7, 0, tzinfo=timezone.utc)
    assert _should_run_daily_prune(t_window, tmp_path, None) is True
    # Already attempted today -> skip
    assert _should_run_daily_prune(t_window, tmp_path, '2026-12-25') is False
    # Other hours (e.g. 08:07 UTC) -> do NOT run outside the fixed daily window
    t_other_hour = datetime(2026, 12, 25, 8, 7, 0, tzinfo=timezone.utc)
    assert _should_run_daily_prune(t_other_hour, tmp_path, None) is False
    # Busy 00:01 UTC -> wait until 00:06
    t_busy = datetime(2026, 12, 25, 0, 1, 0, tzinfo=timezone.utc)
    assert _should_run_daily_prune(t_busy, tmp_path, None) is False
    # Summary file for today already exists -> skip
    (tmp_path / '2026-12-25.json').write_text('{}', encoding='utf-8')
    assert _should_run_daily_prune(t_window, tmp_path, None) is False

