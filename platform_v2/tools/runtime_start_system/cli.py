from __future__ import annotations

import argparse
from datetime import datetime, timezone
import fcntl
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

from platform_v2.shared.terminal_output import (
    print_process_shutdown,
    print_process_start,
    print_process_stop,
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Start SmartSignalHub spot/futures run loops from one command."
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--spot-only",
        action="store_true",
        help="Start only spot run loop.",
    )
    group.add_argument(
        "--futures-only",
        action="store_true",
        help="Start only futures run loop.",
    )
    return parser


def _selected_targets(args: argparse.Namespace) -> list[tuple[str, list[str]]]:
    all_targets = [
        ("spot", [sys.executable, "-m", "platform_v2.spot.app.run_loop"]),
        ("futures", [sys.executable, "-m", "platform_v2.futures.app.run_loop"]),
    ]
    if args.spot_only:
        return [all_targets[0]]
    if args.futures_only:
        return [all_targets[1]]
    return all_targets


def _telegram_target() -> tuple[str, list[str]]:
    return (
        "telegram",
        [sys.executable, "-m", "platform_v2.tools.telegram_bot_system", "--run-forever"],
    )


def _prune_command() -> list[str]:
    return [
        sys.executable,
        "-m",
        "platform_v2.shared.backend.research_evidence.prune",
        "--keep-hours",
        "24",
        "--vacuum-if-over-mb",
        "2048",
    ]


def _should_run_daily_prune(
    now_utc: datetime,
    summary_dir: Path,
    last_attempt_date: str | None,
) -> bool:
    """Run once per UTC day at a fixed quiet window (00:06–00:09 UTC, after the 00:00 cycle)."""
    if now_utc.hour != 0 or not (6 <= now_utc.minute <= 9):
        return False
    today = now_utc.strftime("%Y-%m-%d")
    if last_attempt_date == today:
        return False
    if (summary_dir / f"{today}.json").is_file():
        return False
    return True


def _terminate_children(children: dict[str, subprocess.Popen[bytes]]) -> None:
    for process in children.values():
        if process.poll() is None:
            process.terminate()
    end_time = time.time() + 10
    while time.time() < end_time:
        if all(process.poll() is not None for process in children.values()):
            return
        time.sleep(0.1)
    for process in children.values():
        if process.poll() is None:
            process.kill()


def main() -> int:
    args = _build_parser().parse_args()
    # One owner for terminal and systemd launches alike; no release-copy wrapper.
    lock_path = Path(__file__).resolve().parents[2] / "runtime/research-supervisor.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock = lock_path.open("a+b")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit("SmartSignalHub is already running; refusing a second writer.")
    os.set_inheritable(lock.fileno(), False)
    targets = _selected_targets(args)
    # The normal launcher is intentionally the single source of truth: the
    # inbound Telegram listener must run with the trading loops so commands
    # work without a second terminal.
    targets.append(_telegram_target())
    children: dict[str, subprocess.Popen[bytes]] = {}
    stop_requested = False

    def _request_stop(_sig: int, _frame: object) -> None:
        nonlocal stop_requested
        stop_requested = True

    signal.signal(signal.SIGINT, _request_stop)
    signal.signal(signal.SIGTERM, _request_stop)

    for name, command in targets:
        print_process_start(name=name, command=command)
        children[name] = subprocess.Popen(command)

    summary_dir = Path(__file__).resolve().parents[2] / "runtime/research_health/daily_summaries"
    prune_proc: subprocess.Popen[bytes] | None = None
    last_prune_attempt_date: str | None = None

    try:
        while True:
            if stop_requested:
                print_process_shutdown("stop requested")
                if prune_proc is not None and prune_proc.poll() is None:
                    prune_proc.terminate()
                _terminate_children(children)
                return 0

            for name, process in list(children.items()):
                return_code = process.poll()
                if return_code is not None:
                    print_process_stop(name=name, return_code=return_code)
                    if prune_proc is not None and prune_proc.poll() is None:
                        prune_proc.terminate()
                    _terminate_children(children)
                    return return_code

            if prune_proc is not None:
                rc = prune_proc.poll()
                if rc is not None:
                    if rc != 0:
                        print(f"[evidence-prune] exited with code {rc}", file=sys.stderr, flush=True)
                    prune_proc = None
            else:
                now_utc = datetime.now(timezone.utc)
                if _should_run_daily_prune(now_utc, summary_dir, last_prune_attempt_date):
                    last_prune_attempt_date = now_utc.strftime("%Y-%m-%d")
                    cmd = _prune_command()
                    print_process_start(name="evidence_prune", command=cmd)
                    prune_proc = subprocess.Popen(cmd)

            time.sleep(0.5)
    except KeyboardInterrupt:
        print_process_shutdown("keyboard interrupt")
        if prune_proc is not None and prune_proc.poll() is None:
            prune_proc.terminate()
        _terminate_children(children)
        return 0
