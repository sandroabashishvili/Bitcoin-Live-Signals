from __future__ import annotations

import contextlib
import fcntl
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


STATE_DIR = Path(__file__).resolve().parent / "state"
SUBSCRIBERS_PATH = STATE_DIR / "subscribers.json"
ALERT_CHANNELS = ("spot", "futures", "hedge")


def _utc_now_iso() -> str:
    return datetime.now(tz=timezone.utc).replace(microsecond=0).isoformat()


def _default_alerts() -> dict[str, bool]:
    return {channel: True for channel in ALERT_CHANNELS}


def _normalize_alerts(raw: Any) -> dict[str, bool]:
    prefs = _default_alerts()
    if isinstance(raw, dict):
        for channel in ALERT_CHANNELS:
            if channel in raw:
                prefs[channel] = bool(raw[channel])
    return prefs


@contextlib.contextmanager
def _file_lock(path: Path) -> Iterator[None]:
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_suffix(path.suffix + ".lock")
    with lock_path.open("a+", encoding="utf-8") as lock_fh:
        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)


def _load_payload(path: Path, *, strict: bool = False) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    raw_text = path.read_text(encoding="utf-8")
    if not raw_text.strip():
        return []
    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError:
        if strict:
            raise
        return []
    if not isinstance(payload, list):
        if strict:
            raise ValueError(f"Expected JSON list in {path}")
        return []
    rows: list[dict[str, Any]] = []
    for item in payload:
        if isinstance(item, dict):
            rows.append(item)
    return rows


def _store_payload(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    content = json.dumps(rows, ensure_ascii=False, indent=2) + "\n"
    with tmp_path.open("w", encoding="utf-8") as fh:
        fh.write(content)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp_path, path)


def list_subscribers(path: Path = SUBSCRIBERS_PATH) -> list[dict[str, Any]]:
    return _load_payload(path)


def get_subscriber(chat_id: int, path: Path = SUBSCRIBERS_PATH) -> dict[str, Any] | None:
    for row in _load_payload(path):
        if row.get("chat_id") == chat_id:
            return row
    return None


def get_alert_prefs(chat_id: int, path: Path = SUBSCRIBERS_PATH) -> dict[str, bool]:
    row = get_subscriber(chat_id, path=path)
    if not row:
        return _default_alerts()
    return _normalize_alerts(row.get("alerts"))


def list_active_chat_ids(
    path: Path = SUBSCRIBERS_PATH,
    *,
    channel: str | None = None,
) -> list[int]:
    active_ids: list[int] = []
    normalized_channel = channel.strip().lower() if isinstance(channel, str) and channel.strip() else None
    for row in _load_payload(path):
        if row.get("status") != "active":
            continue
        chat_id = row.get("chat_id")
        if not isinstance(chat_id, int):
            continue
        if normalized_channel in ALERT_CHANNELS:
            prefs = _normalize_alerts(row.get("alerts"))
            if not prefs.get(normalized_channel, True):
                continue
        active_ids.append(chat_id)
    return active_ids


def upsert_subscriber(
    chat_id: int,
    *,
    username: str | None = None,
    first_name: str | None = None,
    path: Path = SUBSCRIBERS_PATH,
) -> dict[str, Any]:
    with _file_lock(path):
        rows = _load_payload(path, strict=True)
        now_iso = _utc_now_iso()
        for row in rows:
            if row.get("chat_id") != chat_id:
                continue
            row["status"] = "active"
            row["updated_at"] = now_iso
            if username is not None:
                row["username"] = username
            if first_name is not None:
                row["first_name"] = first_name
            row["alerts"] = _normalize_alerts(row.get("alerts"))
            _store_payload(path, rows)
            return row
        row = {
            "chat_id": chat_id,
            "username": username,
            "first_name": first_name,
            "status": "active",
            "alerts": _default_alerts(),
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        rows.append(row)
        _store_payload(path, rows)
        return row


def toggle_alert_pref(
    chat_id: int,
    channel: str,
    *,
    path: Path = SUBSCRIBERS_PATH,
) -> dict[str, bool]:
    normalized = channel.strip().lower()
    if normalized not in ALERT_CHANNELS:
        return get_alert_prefs(chat_id, path=path)
    with _file_lock(path):
        rows = _load_payload(path, strict=True)
        now_iso = _utc_now_iso()
        for row in rows:
            if row.get("chat_id") != chat_id:
                continue
            prefs = _normalize_alerts(row.get("alerts"))
            prefs[normalized] = not prefs[normalized]
            row["alerts"] = prefs
            row["updated_at"] = now_iso
            _store_payload(path, rows)
            return prefs
        return _default_alerts()


def deactivate_subscriber(chat_id: int, path: Path = SUBSCRIBERS_PATH) -> bool:
    with _file_lock(path):
        rows = _load_payload(path, strict=True)
        changed = False
        now_iso = _utc_now_iso()
        for row in rows:
            if row.get("chat_id") != chat_id:
                continue
            if row.get("status") != "inactive":
                row["status"] = "inactive"
                row["updated_at"] = now_iso
                changed = True
        if changed:
            _store_payload(path, rows)
        return changed
