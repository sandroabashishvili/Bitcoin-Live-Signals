"""Daily retention prune & summary for raw research_evidence tables.

Keeps recent raw Binance HTTP payloads (`market_acquisition_events`),
`research_input_revisions`, and their referenced `research_blobs` (default: 24h),
writes a compact daily summary JSON before pruning, and preserves 100% of
trading history (`runtime_*`), `decision_observations`, `cycle_attempt_events`,
`cycle_gap_events`, `research_runs`, and `execution_cycle_receipts`.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
import time
import zlib

SHA256_RE = re.compile(r'"([0-9a-f]{64})"')
PRUNABLE_TABLES = (
    'market_acquisition_events',
    'research_input_revisions',
    'research_blobs',
)


def _extract_shas(text: str) -> list[str]:
    if not text:
        return []
    return SHA256_RE.findall(text)


def _load_latest_runtime_row(db: sqlite3.Connection, system: str, family: str) -> dict | None:
    try:
        row = db.execute(
            'SELECT date_iso, payload_json FROM runtime_rows '
            'WHERE system=? AND family=? ORDER BY date_iso DESC, ordinal DESC LIMIT 1',
            (system, family),
        ).fetchone()
    except sqlite3.OperationalError:
        return None
    if row is None:
        return None
    try:
        data = json.loads(row[1])
    except (ValueError, TypeError):
        return None
    if isinstance(data, dict):
        data.setdefault('_date_iso', row[0])
        return data
    return None


def _collect_system_activity(db: sqlite3.Connection, system: str, since_ms: int) -> dict:
    out: dict[str, int] = {}
    for kind, key in (
        ('COMMITTED', 'committed_cycles_24h'),
        ('FAILED', 'failed_cycles_24h'),
        ('INTERRUPTED', 'interrupted_cycles_24h'),
    ):
        row = db.execute(
            'SELECT COUNT(*) FROM cycle_attempt_events WHERE system=? AND kind=? AND at_ms>=?',
            (system, kind, since_ms),
        ).fetchone()
        out[key] = int(row[0]) if row else 0
    row = db.execute(
        "SELECT COUNT(*) FROM cycle_gap_events WHERE system=? AND kind='DETECTED' AND at_ms>=?",
        (system, since_ms),
    ).fetchone()
    out['gaps_detected_24h'] = int(row[0]) if row else 0
    row = db.execute(
        "SELECT COUNT(*) FROM decision_observations WHERE system=? AND kind='LIVE_OBSERVED' AND at_ms>=?",
        (system, since_ms),
    ).fetchone()
    out['decisions_observed_24h'] = int(row[0]) if row else 0
    return out


def _pick(data: dict | None, keys: tuple[str, ...]) -> dict | None:
    if not isinstance(data, dict):
        return None
    return {k: data[k] for k in keys if k in data}


def _collect_trading_summary(db: sqlite3.Connection, since_ms: int) -> dict:
    spot_metrics = _load_latest_runtime_row(db, 'spot', 'metrics')
    fut_metrics = _load_latest_runtime_row(db, 'futures', 'futures_metrics')
    hedge_summary = _load_latest_runtime_row(db, 'hedge', 'hedge_daily_summaries')
    return {
        'spot': {
            'activity': _collect_system_activity(db, 'spot', since_ms),
            'metrics': _pick(spot_metrics, (
                'date', 'equity', 'total_net_pnl', 'net_return_pct', 'fees_paid',
                'closed_positions', 'win_rate', 'tp_hits', 'sl_hits', 'profit_lock_hits',
                'today_buy_signals', 'today_denied_entries', 'today_total_signals',
            )),
        },
        'futures': {
            'activity': _collect_system_activity(db, 'futures', since_ms),
            'metrics': _pick(fut_metrics, (
                'date', 'equity', 'total_net_pnl', 'net_return_pct', 'total_fees_paid',
                'closed_positions', 'win_rate', 'long_positions', 'long_net_pnl',
                'short_positions', 'short_net_pnl', 'tp_hits', 'sl_hits', 'profit_lock_hits',
                'today_long_signals', 'today_short_signals', 'today_denied_entries',
                'today_total_signals',
            )),
        },
        'hedge': _pick(hedge_summary, (
            'date', 'equity_usdt', 'realized_pnl_usdt', 'unrealized_pnl_usdt',
            'total_fees_usdt', 'reset_count', 'liquidation_risk', 'margin_used_pct',
            'max_drawdown_pct',
        )),
    }


def _find_cutoff_id(db: sqlite3.Connection, table: str, cutoff_ms: int) -> int:
    """Binary-search monotonic AUTOINCREMENT id to avoid full-table scans on huge tables."""
    bounds = db.execute(f'SELECT MIN(id), MAX(id) FROM {table}').fetchone()
    if not bounds or bounds[0] is None or bounds[1] is None:
        return 0
    lo, hi = int(bounds[0]), int(bounds[1])
    # Give a 5-minute safety buffer for minor cross-process timestamp jitter.
    safe_cutoff = cutoff_ms - 300_000
    ans = hi + 1
    while lo <= hi:
        mid = (lo + hi) // 2
        row = db.execute(f'SELECT id, at_ms FROM {table} WHERE id >= ? ORDER BY id ASC LIMIT 1', (mid,)).fetchone()
        if row is None:
            break
        if int(row[1]) >= safe_cutoff:
            ans = int(row[0])
            hi = mid - 1
        else:
            lo = int(row[0]) + 1
    return ans


def _collect_keep_blobs(db: sqlite3.Connection, cutoff_ms: int) -> set[str]:
    """Collect all SHA-256 blob digests referenced within the retention window, including chunks."""
    keep: set[str] = set()
    chunk_candidates: set[str] = set()
    for table in ('market_acquisition_events', 'research_input_revisions', 'decision_observations'):
        start_id = _find_cutoff_id(db, table, cutoff_ms)
        for (payload,) in db.execute(
            f'SELECT payload_json FROM {table} WHERE id >= ? AND at_ms >= ?', (start_id, cutoff_ms)
        ):
            shas = _extract_shas(payload)
            keep.update(shas)
            # Only input revisions and decision observations reference chunked-index parent blobs;
            # child chunks themselves are leaf row lists and never contain nested chunks.
            if table != 'market_acquisition_events':
                chunk_candidates.update(shas)

    # Single-level expansion of parent chunked-index blobs ({"identity": ..., "chunks": [...]})
    candidates = list(chunk_candidates)
    for i in range(0, len(candidates), 500):
        batch = candidates[i:i + 500]
        placeholders = ','.join('?' for _ in batch)
        for (_sha, comp) in db.execute(
            f'SELECT sha256, compressed_json FROM research_blobs WHERE sha256 IN ({placeholders})',
            batch,
        ):
            try:
                raw = zlib.decompress(comp).decode('utf-8', errors='ignore')
            except Exception:
                continue
            if '"chunks"' in raw and raw.startswith('{'):
                keep.update(_extract_shas(raw))
    return keep


def _restore_no_delete_triggers(db: sqlite3.Connection) -> None:
    for table in PRUNABLE_TABLES:
        db.execute(
            f"CREATE TRIGGER IF NOT EXISTS {table}_no_delete "
            f"BEFORE DELETE ON {table} BEGIN "
            f"SELECT RAISE(ABORT, 'research evidence is append-only'); END"
        )


def prune_database(
    database: Path,
    *,
    summary_dir: Path | None = None,
    keep_hours: int = 24,
    vacuum: bool = False,
    vacuum_if_over_mb: int = 2048,
    dry_run: bool = False,
    now_ms: int | None = None,
) -> dict:
    """Prune old raw evidence rows (>keep_hours) and write a daily summary JSON."""
    if keep_hours < 1:
        raise ValueError('keep_hours must be >= 1')
    db_path = Path(database)
    if not db_path.exists():
        raise FileNotFoundError(f'Database not found: {db_path}')

    now = int(time.time() * 1000) if now_ms is None else int(now_ms)
    cutoff_ms = now - keep_hours * 3600 * 1000
    size_before = db_path.stat().st_size

    db = sqlite3.connect(db_path, timeout=30, isolation_level=None)
    try:
        db.execute('PRAGMA busy_timeout=30000')
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not set(PRUNABLE_TABLES).issubset(tables):
            raise RuntimeError(f'Missing research evidence tables in {db_path}')

        trading_summary = _collect_trading_summary(db, cutoff_ms)
        mae_start_id = _find_cutoff_id(db, 'market_acquisition_events', cutoff_ms)
        rir_start_id = _find_cutoff_id(db, 'research_input_revisions', cutoff_ms)
        mae_to_delete = int(db.execute(
            'SELECT COUNT(*) FROM market_acquisition_events WHERE id < ?', (mae_start_id,)
        ).fetchone()[0]) + int(db.execute(
            'SELECT COUNT(*) FROM market_acquisition_events WHERE id >= ? AND at_ms < ?',
            (mae_start_id, cutoff_ms),
        ).fetchone()[0])
        rir_to_delete = int(db.execute(
            'SELECT COUNT(*) FROM research_input_revisions WHERE id < ?', (rir_start_id,)
        ).fetchone()[0]) + int(db.execute(
            'SELECT COUNT(*) FROM research_input_revisions WHERE id >= ? AND at_ms < ?',
            (rir_start_id, cutoff_ms),
        ).fetchone()[0])
        total_blobs_before = int(db.execute('SELECT COUNT(*) FROM research_blobs').fetchone()[0])

        keep_shas = _collect_keep_blobs(db, cutoff_ms)
        blobs_to_delete_est = max(0, total_blobs_before - len(keep_shas))

        pruned_mae = 0
        pruned_rir = 0
        pruned_blobs = 0
        vacuumed = False

        if not dry_run:
            db.execute('CREATE TEMP TABLE _prune_keep_blobs (sha256 TEXT PRIMARY KEY)')
            if keep_shas:
                db.executemany(
                    'INSERT OR IGNORE INTO _prune_keep_blobs(sha256) VALUES (?)',
                    [(s,) for s in keep_shas],
                )
            db.execute('BEGIN IMMEDIATE')
            try:
                for table in PRUNABLE_TABLES:
                    db.execute(f'DROP TRIGGER IF EXISTS {table}_no_delete')
                pruned_mae = (
                    db.execute(
                        'DELETE FROM market_acquisition_events WHERE id < ?', (mae_start_id,)
                    ).rowcount
                    + db.execute(
                        'DELETE FROM market_acquisition_events WHERE id >= ? AND at_ms < ?',
                        (mae_start_id, cutoff_ms),
                    ).rowcount
                )
                pruned_rir = (
                    db.execute(
                        'DELETE FROM research_input_revisions WHERE id < ?', (rir_start_id,)
                    ).rowcount
                    + db.execute(
                        'DELETE FROM research_input_revisions WHERE id >= ? AND at_ms < ?',
                        (rir_start_id, cutoff_ms),
                    ).rowcount
                )
                pruned_blobs = db.execute(
                    'DELETE FROM research_blobs WHERE sha256 NOT IN (SELECT sha256 FROM _prune_keep_blobs)'
                ).rowcount
                _restore_no_delete_triggers(db)
                db.execute('COMMIT')
            except BaseException:
                db.execute('ROLLBACK')
                try:
                    db.execute('BEGIN IMMEDIATE')
                    _restore_no_delete_triggers(db)
                    db.execute('COMMIT')
                except Exception:
                    pass
                raise
            finally:
                db.execute('DROP TABLE IF EXISTS _prune_keep_blobs')

            db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
            current_size = db_path.stat().st_size
            should_vacuum = vacuum or (
                vacuum_if_over_mb > 0 and current_size > vacuum_if_over_mb * 1024 * 1024
            )
            if should_vacuum:
                db.execute('VACUUM')
                db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
                vacuumed = True

        retained_blobs = int(db.execute('SELECT COUNT(*) FROM research_blobs').fetchone()[0])
    finally:
        db.close()

    size_after = db_path.stat().st_size
    dt = datetime.fromtimestamp(now / 1000, tz=timezone.utc)
    report = {
        'date_utc': dt.strftime('%Y-%m-%d'),
        'generated_at_utc': dt.strftime('%Y-%m-%dT%H:%M:%SZ'),
        'database': str(db_path),
        'dry_run': dry_run,
        'keep_hours': keep_hours,
        'cutoff_ms': cutoff_ms,
        'db_size_bytes_before': size_before,
        'db_size_bytes_after': size_after,
        'reclaimed_bytes': max(0, size_before - size_after),
        'vacuumed': vacuumed,
        'pruned': {
            'market_acquisition_events': mae_to_delete if dry_run else pruned_mae,
            'research_input_revisions': rir_to_delete if dry_run else pruned_rir,
            'research_blobs': blobs_to_delete_est if dry_run else pruned_blobs,
        },
        'retained': {
            'research_blobs': len(keep_shas) if dry_run else retained_blobs,
        },
        'trading_summary': trading_summary,
    }

    if summary_dir is not None and not dry_run:
        out_dir = Path(summary_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        encoded = json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + '\n'
        for name in (f"{report['date_utc']}.json", 'latest.json'):
            target = out_dir / name
            tmp = out_dir / (name + '.tmp')
            tmp.write_text(encoded, encoding='utf-8')
            tmp.replace(target)

    return report


def main() -> int:
    root = Path(__file__).resolve().parents[4]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--database',
        type=Path,
        default=root / 'platform_v2/runtime/database/smartsignalhub_trading.sqlite3',
    )
    parser.add_argument(
        '--summary-dir',
        type=Path,
        default=root / 'platform_v2/runtime/research_health/daily_summaries',
    )
    parser.add_argument('--keep-hours', type=int, default=24)
    parser.add_argument('--vacuum', action='store_true')
    parser.add_argument('--vacuum-if-over-mb', type=int, default=2048)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    report = prune_database(
        args.database,
        summary_dir=args.summary_dir,
        keep_hours=args.keep_hours,
        vacuum=args.vacuum,
        vacuum_if_over_mb=args.vacuum_if_over_mb,
        dry_run=args.dry_run,
    )
    print(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
