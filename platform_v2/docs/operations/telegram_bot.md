# Telegram Bot (`telegram_bot_system` v2)

Status: `active - v2 (inline menu, admin controls, alert filters, anti-spam, 403 auto-cleanup)`  
Created: `2026-05-19`  
Updated: `2026-12-27`  
Purpose: Telegram bot commands, alerts, security boundaries, and formatting rules.

## Core Principles

Telegram bot never calculates trading/accounting truth. It reads backend/runtime-prepared SQLite documents for:

- latest 15m Spot & Futures signals
- open & closed positions
- ROE, unrealized PnL, realized PnL, capital, net return, elapsed duration

Telegram remains a transport and notification layer.

## Security & Access Model (Public Bot + Admin Controls)

- **Public subscription:** Any Telegram user may subscribe via `/start` (unless `TELEGRAM_ALLOWED_CHAT_IDS` is explicitly configured as a private allowlist).
- **Admin isolation:** `TELEGRAM_ADMIN_CHAT_IDS` (default `6144050635`) restricts `/health` and `/subscribers` strictly to administrators. Non-admins receive a rejection message.
- **Admin subscriber alerts:** Whenever a new or paused user runs `/start` or `/stop`, administrators immediately receive a notification in Telegram with user name, `@username`, `chat_id`, and active/total counts.
- **Anti-spam rate limit:** Non-admin users are throttled to max 1 command/callback every `1.5s`.
- **403 auto-cleanup:** If Telegram returns `HTTP 403` (user blocked the bot), `notifier.py` automatically marks that subscriber `inactive`.
- **EU/GDPR & Disclaimer:** `/start` displays an educational simulation disclaimer plus links to `/about/` and `/privacy/`. No email or personal data beyond Telegram `chat_id`/profile metadata is stored.

## Commands & UX

The Telegram `/` command menu is intentionally minimal (5 entries) because all views are accessible via interactive **Inline Keyboards** (`callback_query` edits messages in place):

```text
/menu      Open main inline menu
/signal    Latest 15m Spot & Futures signal + Next Signal countdown
/positions Currently open Spot, Futures & Hedge positions
/settings  Toggle Spot / Futures / Hedge alert channels individually
/stop      Pause all alerts
```

Additional direct commands (also reachable via inline buttons): `/start`, `/summary` (includes `Invested`, `Total Equity`, `Total Net PnL (%)`, and `Elapsed`), `/recent` (last 5 closed trades), `/spot`, `/futures`, `/hedge`, `/capital`, `/status`, `/help`.

Admin-only commands:

```text
/health       Real freshness check in minutes (Fresh / Lagging / Stale) + listener & subscriber count
/subscribers  List subscribers with status and enabled alert channels
```

CLI utility (run on server via `~/SmartSignalHub/venv/bin/python`):

```bash
cd ~/SmartSignalHub
venv/bin/python -m platform_v2.tools.telegram_bot_system --status
venv/bin/python -m platform_v2.tools.telegram_bot_system --set-commands
venv/bin/python -m platform_v2.tools.telegram_bot_system --poll-once
venv/bin/python -m platform_v2.tools.telegram_bot_system --run-forever
```

## Runtime Sources & Polling

- Reads prepared SQLite runtime-store tables (`smartsignalhub_trading.sqlite3`):
  - Spot: `metrics`, `positions`, `signals`
  - Futures: `futures_metrics`, `futures_positions`, `futures_signals`
  - Hedge: `hedge_daily_summaries`
- Single-instance lock: `platform_v2/tools/telegram_bot_system/state/listener.lock` (`fcntl`).
- Persists `next_offset` in SQLite runtime state; applies progressive backoff + `Retry-After` handling on HTTP `429` / `5xx`.

## Subscriber State

Stored outside Git in:

```text
platform_v2/tools/telegram_bot_system/state/subscribers.json
```

Each subscriber record includes per-channel alert preferences:

```json
"alerts": { "spot": true, "futures": true, "hedge": true }
```

## Formatting Rules

- HTML formatting with **one metric per line** for clean mobile readability.
- Trade opened alerts include `Entry`, `TP (+%)`, `SL (-%)`, `R:R`, `Score`, vertical `Account` block, and inline URL buttons: **`📈 Open Live Chart`** (`chart_spot/` or `chart_futures/`) and **`📊 Signals Page`**.
- Trade closed alerts normalize outcomes (`TP_HIT` / `TP HIT` → `TAKE PROFIT HIT`, `SL_HIT` → `STOP LOSS HIT`, `PROFIT_LOCK_HIT` → `PROFIT LOCK HIT`, `FORCE_CLOSE` → `FORCE CLOSED`).
