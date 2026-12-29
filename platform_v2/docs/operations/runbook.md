# Operating Guide and Current Status

Updated: 2026-12-29. This is the single maintained entry point for current status,
everyday commands and next work. Technical specifications remain in their module
and topic documents. Dated reports describe historical checkpoints, not current deployment.

## 2026-12-29: Hetzner VPS 24/7, Live Charts, Signals, Telegram Bot v2 & DB Prune

- **24/7 Production Host (`sandro-hub`, `2.31.206.75`, Ubuntu 26.04 LTS):**
  `smartsignalhub-runtime.service`, `smartsignalhub-news.timer` (`06:10`/`16:10 UTC`),
  and Caddy HTTPS (`https://livetradingsignals.de/`, HSTS + `Cache-Control: public, no-cache` on CSS/JS)
  run 24/7 on Hetzner Cloud VPS (`cycle_gap_events = 0` since migration).
  Deploys run from local WSL via `~/workspace_tools/server_ops/deploy_server.sh`
  (excludes `.env`, `*.sqlite3*`, `telegram_bot_system/state/`, `chart_*/data/`, `news/data/`, `runtime/research_health/`).
  Daily DB backups run at `19:00` via Windows Task Scheduler (`Evening GPU Sync` → `evening_gpu_sync.sh` → `pull_db.sh` → Google Drive `Backups/SmartSignalHub_Server_DB`, keeping last 3).
- **Live Candlestick Charts & Signals Redesign:**
  Added interactive `chart_spot/` & `chart_futures/` (`platform_v2/shared/frontend/charts/live_candle_chart/`,
  Lightweight Charts v4.2.1, bounded atomic JSON export `5m=6000 / 15m=6000 / 4h=1500`, 15m `HEAD` auto-refresh,
  mobile fullscreen & touch price-axis zoom, Profit Lock `LOCK` line) and redesigned `overview_spot/` & `overview_futures/`
  under the `Signals` tab.
- **Telegram Bot v2 (`platform_v2/tools/telegram_bot_system/`):**
  Inline keyboards, admin/public separation (`TELEGRAM_ADMIN_CHAT_IDS=6144050635`), per-channel alert toggles
  (`spot`/`futures`/`hedge`), `HTTP 403` auto-deactivation, and atomic `fcntl.flock` subscriber persistence (`10/10` tests OK).
- **Trading DB Size & Hedge Fixes:**
  Removed noisy `@recorded_read` from `sqlite_document_queries.read_document` (previously 96% of `research_input_revisions`),
  tightened daily prune in `runtime_start_system/cli.py` to `--keep-hours 6 --vacuum-if-over-mb 512`, and fixed
  `futures_hedge` `lowest_equity_usdt` (now includes live mark-to-market `equity_usdt`) and `side_imbalance_ratio` (`None` instead of `999.0`).

## 2026-12-25: Daily 24h raw evidence retention & ZIP-only backup sync

- **Raw evidence retention (`prune.py`):** A 2-month audit showed `smartsignalhub_trading.sqlite3`
  reached 23.94 GiB (with 99.5% from unpruned `research_blobs` and `research_input_revisions`,
  while all Spot/Futures/Hedge trading history in `runtime_rows` is ~80 MiB).
  `platform_v2.shared.backend.research_evidence.prune` now retains the latest **24 hours**
  of raw `market_acquisition_events`, `research_input_revisions`, and their referenced
  `research_blobs`, writes a compact daily summary JSON to
  `platform_v2/runtime/research_health/daily_summaries/YYYY-MM-DD.json`, and leaves
  `runtime_*`, `decision_observations`, `cycle_attempt_events`, `cycle_gap_events`,
  `research_runs`, and `execution_cycle_receipts` untouched (restoring append-only triggers).
  Scheduled automatically once per UTC day by `runtime_start_system` at a fixed quiet
  window (`00:06–00:09 UTC`, right after the `00:00` cycle completes).
- **Health monitor backup check:** `platform_v2/tools/runtime_start_system/monitor.py` now
  recognizes the ZIP-only `~/backups/smartsignalhub/latest_manifest.json` when all 3
  runtime SQLite databases are listed in that verified backup manifest.
- **Hedge strategy upgrade (`futures_hedge`):** Added 30-position cap (`MAX_TOTAL_OPEN_POSITIONS = 30`),
  `Profit Vault` (`3,000 USDT` working capital cap; post-reset profits locked permanently in `vault_usdt`),
  incremental `runtime_state` (`hedge / hedge_engine`), updated Telegram bot summaries to use `Total Equity` + `Vault`,
  and refreshed `overview_hedge` with 18-card Capital Snapshot, `LONG/SHORT Realized`, paginated/expandable
  `Reset History` & `Hedge Entries`, and `explanation_system` tooltips.
- **MTF timeframe weighting (`spot` & `futures`):** Updated `direction_mtf_score` to `4h = 2.0`,
  `15m = 1.5`, `5m = 0.5` (gate `>= 2.5`) so `5m + 15m` alone (`2.0`) cannot pass the MTF gate when `4h` disagrees.
- **Public About page:** Added `/about/` to `public_site` and shared navigation across all Spot/Futures/Hedge pages.

## 2026-10-20: normal project runs directly, without deployment snapshots

Later October 20 cleanup: the separate `/home/sandro/runtime_archives/` recovery
set was deleted at the user's explicit request. Backups remain under
`/home/sandro/backups/`; the monitor now checks only that backup location.
Historical archive paths below are dated records, not available recovery files.
No exact duplicate of the deleted October 18 state is asserted. The live trading
databases and the one historical Spot market dataset are unaffected.

The owning user service now executes `venv/bin/python -m
platform_v2.tools.runtime_start_system` directly from the normal checkout.
The `deployment/` directory and operational source bundles have been removed.
Startup configuration, the service template, Windows session script and health
monitor are in `platform_v2/tools/runtime_start_system/`. Native SQLite is in
`platform_v2/shared/native/sqlite/`. Code changes need a service restart, not a
release build or code-copy promotion. The single-owner lock is in the normal
launcher. Trading formulas, config identities, databases, positions and the
October 18 epoch are preserved. Source mode is truthfully recorded as WORKING_TREE;
no immutable-release guarantee is claimed. Historical code/experiment outputs
and one-time relocation/epoch-cutover tools were retired, not silently redeployed.
Maintained regression tests and the market-history dataset remain intact;
backup retention is governed by the later October 20 cleanup note above.

## Historical: 2026-10-19 relocation (superseded October 20)

The active deployment now lives at
`/home/sandro/SmartSignalHub/platform_v2/deployment/`, with configuration in
`deploy/`, one selected code snapshot in `releases/`, and its native library in
`sqlite/`. The user service, installed health-monitor cron entry and Windows
`SmartSignalHub-WSL` sign-in task now target this location. The former research
deployment was removed on October 20 after dependency and health checks. The
current verified source and SQLite library remain in this operational directory.
Migration before-files are historical evidence, not directly restorable launch
configuration: their old paths no longer exist.

This is a path relocation, not a strategy promotion or trading reset. The code
hash remains `1f4295af7a8832beb669616243ad343e7e5491c34fd2e40a718be71ea0b40e3f`;
the October 18 activation epoch, strategy configuration and live databases are
preserved. Working-tree changes still require explicit promotion into the selected
snapshot; restarting alone does not promote code. Local before/after migration
evidence is under `platform_v2/deployment/migration/`.

## 2026-10-18: new all-system trading collection epoch

This dated checkpoint supersedes older references below to the unchanged September
28 activation epoch. The approved strategy release and SQLite runtime are unchanged.
Spot, Futures and Hedge paper accounts were reset to fresh 3,000 USDT accounts;
market_data and content were preserved in place. Expected first candle close is
2026-10-18 15:29:59.999 UTC; the successful process start was 15:43:17 UTC.
Actual first observations/receipts are recorded, not backdated synthetic decisions.

Verified archive and cutover report:
`/home/sandro/runtime_archives/trading_epoch_2026-10-18_v1/REPORT.md`.
Current retention/restore instructions:
`/home/sandro/runtime_archives/trading_epoch_2026-10-18_v1/RETENTION.md`.
After user-approved cleanup, only the verified self-contained `database/` backup
set remains; `raw_trading/` and older trial/legacy-report archives were removed.
Activation and monitor expectations now reference the new epoch. Initial bootstrap
failure was corrected by explicitly initializing projection schema before startup;
its FAILED/INTERRUPTED evidence was retained, so recent-failure health can warn
temporarily. Both first subsequent cycles committed successfully. This is not a
claim of full operational signoff, uninterrupted future collection, or profitability.

## Earlier deployment checkpoint

The local simulation service and research evidence collection are active. R2.1
activation began 2026-09-28 06:00:10 UTC (08:00:10 Europe/Berlin); the first expected
collection candle closed at 05:59:59.999 UTC. Earlier history is not relabelled as
first-live evidence. The service uses a pinned Python source bundle and verified
private SQLite 3.51.3. Updating checkout files or GitHub does not update that bundle.
A service restart alone also does not select a new release.

Immutable observations, input capture, cycle receipts, atomic simulation publication,
backfill provenance and independent health monitoring are enabled. Three-database
backup/restore verification and isolated validation passed; the implementation
checkpoint recorded 74 passing tests. These are dated results, not a test run on
every future revision. Strategy profitability is not established.

**Long-run operational acceptance passed on 2026-10-05.** The first repeat reboot
reproduced a WSL 2.5.9/WSLg runtime-directory overlay that hid the user systemd bus.
WSL was upgraded through Microsoft's supported updater to 3.0.1 (kernel
6.18.40.1-1), followed by another full Windows reboot. That boot exposed one
`/run/user/1000` mount, a working bus, one enabled/active runtime service and one
parent with the expected Spot, Futures and Telegram children. Fresh Spot,
Futures and Hedge cycles committed against the same pinned release and databases;
the independent health report had no issues. No custom root mount workaround was
installed. The monitor's `ready_for_signoff` field deliberately remains false by
design; operational acceptance is recorded here and in the dated local evidence.

Local evidence (not shipped with GitHub):
- `/home/sandro/runtime_archives/trading_epoch_2026-10-18_v1/retired_metadata/research_snapshots_2026-10-18/readiness_R21_20260928/REPORT.md` — activation checkpoint.
- `/home/sandro/runtime_archives/trading_epoch_2026-10-18_v1/retired_metadata/research_snapshots_2026-10-18/readiness_R21_20260928/user-bus-repair.md` — later boot finding.
- `/home/sandro/runtime_archives/trading_epoch_2026-10-18_v1/retired_metadata/research_snapshots_2026-10-18/readiness_R21_20260928/boot-acceptance-20261005.md` — WSL update and final reboot acceptance.
- `/home/sandro/SmartSignalHub/platform_v2/tools/runtime_start_system/` — current operational startup and monitoring configuration.
Preserve the release and SQLite library referenced by activation configuration.

### Hedge maintenance release — 2026-10-08

Pinned Python release updated to
`73ff648436ab29e208719b998dad0b428cf227909c21c2af741b87829954c743`.
The successor bundle changes only five Hedge files: overview page builder,
renderer, backend overview content, equity-risk helper and replay service.
Other pinned Python source, Spot/Futures parameters, SQLite library, database
paths and the original September 28 activation epoch are unchanged. New run
records identify the new release; previous evidence remains identified by its
original release and is not relabelled.

Hedge report selection and equity statistics now belong to backend services.
Peak drawdown and loss below starting capital are separate metrics, visible on
the overview with explanations. On copied runtime data, old/new replay account
payloads matched exactly apart from the intended risk fields. Pre-activation
validation passed 65 relevant tests and 19 tests through the candidate pinned
importer. Three-database online backup and restore verification passed at
`~/backups/smartsignalhub/hedge-update-20261008/`.

Release manifest, previous activation/monitor configuration and deployment
verification are under `/home/sandro/runtime_archives/trading_epoch_2026-10-18_v1/retired_metadata/research_snapshots_2026-10-18/hedge_update_20261008/`.
Live acceptance verified one parent and the three expected children on the final
release, unchanged Spot/Futures config identities, retained research counts,
zero gap detections and no health issues. The generated Hedge page matches the
versioned replay summary and includes both explanation drawers. The initial
metric release completed a Futures/Hedge cycle; the final content-only correction
rebuilt the page from that summary and passed the normal startup duplicate-cycle
guard. See `live-acceptance.json` and `REPORT.md` in the evidence directory.
The original immutable release is retained for rollback. This maintenance does
not constitute a new strategy or predictive-research promotion.

### Spot trade-flow collector maintenance — 2026-10-14

The selected pinned release is
`41a68287bc792dd9a77189f039fd5829545a90a48896f40e5a1ecebf65599778`.
It changes exactly five Spot input-path files from the previous release
`ca9071e09ab28ac9a82c5a82bc4b80d0b345f13b7b8ec9758c22aefe6af3666b`.
ORDERBOOK now receives the complete executed-trade flow for the exact closed
15-minute candle, paginated by aggregate-trade ID, with explicit coverage metadata.
Incomplete, legacy-unverified and mismatched-window context fails closed.
Scoring formulas, configuration identities, Futures/Hedge code, position rules,
SQLite library and original activation epoch are unchanged. Historical input
rows are preserved; this is not a research candidate promotion.

Validation: 286 Spot/research tests and 30 tests through the pinned importer passed.
A public-market preflight collected 4,768 aggregate trades in five pages without
writing live databases. Scoped online backups of the three runtime databases were
restore-verified under `~/backups/smartsignalhub/orderflow-fix-20261014/`.
Deployment files and acceptance evidence are under
`/home/sandro/runtime_archives/trading_epoch_2026-10-18_v1/retired_metadata/research_snapshots_2026-10-18/orderflow_fix_20261014/`; `live-acceptance.json` confirms the
first committed cycle used 5,828 trades across six responses, matching captured
raw quantities and retaining all 2,878 previous orderflow rows. The post-activation
health check passed with only the unchanged historical gap-review flags; no open
or failed attempts and no incomplete decision evidence were found. The service restarted at
06:04:26 UTC and correctly skipped the already committed previous candle.
The previous immutable release and deployment configuration are retained for
rollback. Historical `GAP_HISTORY_REVIEW` flags (27 detections per system before
this maintenance) are not cleared or represented as newly caused by this release.

### Futures trade-flow collector maintenance — 2026-10-15

Selected pinned release:
`1f4295af7a8832beb669616243ad343e7e5491c34fd2e40a718be71ea0b40e3f`.
Exactly five Futures input-path files changed from the preceding Spot-corrected
release. Futures now fetches the exact closed decision candle using aggregate-ID
pagination and rejects incomplete, legacy/unverified or wrong-candle flow. API
errors propagate rather than becoming empty-volume snapshots. Supported collection
windows are 1m/5m/15m/30m; production uses 15m. Component scoring, configuration
identities, entry and position rules, Spot/Hedge code and the original activation
epoch are unchanged. Historical evidence is not relabelled or erased.

379 regression tests and 36 exact-pinned-importer tests passed. Public-market
preflight captured 17,370 trades across 18 responses for one closed 15m candle
without live database writes. Three-runtime-database online copies and restore
verification passed under `~/backups/smartsignalhub/futures-orderflow-fix-20261015/`.
The service restarted at 05:55:45 UTC and skipped the already committed old candle.
Deployment/rollback files and verification scripts are under
`/home/sandro/runtime_archives/trading_epoch_2026-10-18_v1/retired_metadata/research_snapshots_2026-10-18/futures_orderflow_fix_20261015/`. Completed first-cycle and
health acceptance require `live-acceptance.json`, `after-health.json` and
`completion_manifest.json`; selection/restart alone does not establish acceptance.
First-cycle input and commit acceptance passed: 30,620 trades across 31 responses
for the closed 05:45–05:59:59.999 UTC candle, with raw response counts/quantities
matching the consumed snapshot and all 2,977 old Futures orderflow rows preserved.
The previous immutable release is retained. Existing historical gap-review flags
are not cleared by a data-collector repair. This is not a strategy promotion.

## Everyday operation on the configured WSL host

Run these commands in Ubuntu:

```bash
systemctl --user status smartsignalhub-runtime.service --no-pager
journalctl --user -u smartsignalhub-runtime.service -n 100 --no-pager
journalctl --user -u smartsignalhub-runtime.service -f
cat ~/SmartSignalHub/platform_v2/runtime/research_health/latest.json
```

Ctrl+C closes the log viewer only. The service owns one parent with Spot, Futures
and Telegram children; Futures also updates Hedge replay. Windows task
`SmartSignalHub-WSL` starts WSL at the configured user's sign-in, not before login.
Repeated service start requests do not create extra instances.

```bash
systemctl --user stop smartsignalhub-runtime.service
systemctl --user start smartsignalhub-runtime.service
systemctl --user restart smartsignalhub-runtime.service
```

Stop/start preserves databases. An intentional stop remains stopped for that
session; enabled startup can start it on the next boot/sign-in. Do not run
`python3 -m platform_v2.tools.runtime_start_system` beside the service.
A fresh source clone does not include this host's service, release or private
configuration; see [fresh setup](source_repository.md).

## Monitoring, data and backups

Local cron checks health at minutes 05, 20, 35 and 50. It reports stale/incomplete
cycles, evidence failures, identity drift, database/disk/WAL issues and backup age.
It does not create backups; manifest age is not a restore test. Read `issues` and
`ready_for_signoff` separately. No Codex automation is involved.

The three canonical SQLite databases are under `platform_v2/runtime/database/`.
Market candles cover 1m, 5m, 15m and 4h; UTC timestamps ending in Z are not local
time. Candle open and close times differ. Running candles are not closed-candle
history. Orderflow stores its values in `payload_json`; empty OHLC columns in
those rows are expected. Filter `dataset = candles` to inspect price bars.
Backfilled market candles do not recreate missed live decisions.

Use SQLite online backup for an inspection copy, rather than copying a changing
main DB alone. On Windows, open a verified self-contained copy on a local Windows
path. Such a copy does not refresh itself. Do not delete live WAL/SHM companions.

```bash
~/workspace_tools/backup/run.sh
~/workspace_tools/backup/run.sh --mode full
```

Daily covers projects, workspace tools and docs; full adds private recovery and
selected Windows/Codex state, not a complete disk image. Local output is under
`~/backups/{smartsignalhub,home,private,windows}`. Daily warns and skips unavailable
external targets; full reports them as failures. Verify results and manifests.
See [backup and reset details](backup_and_reset.md). A reset is destructive to the
current research epoch and is not part of ordinary maintenance.

## Local website and GitHub

```bash
python3 -m http.server 8080 --bind 127.0.0.1 --directory "$HOME/SmartSignalHub"
```

Open `/platform_v2/public_site/`, `/platform_v2/spot/dashboard/` or
`/platform_v2/futures/dashboard/` on that local server.

Source code is on `main` (GitHub). Production runtime, dashboards, and news run
24/7 directly on the Hetzner VPS (`sandro-hub`, Caddy HTTPS) at
`https://livetradingsignals.de/`. Runtime DBs, credentials, logs and backups do
not belong on GitHub.

Configured schedules:
- Local PC: `github-sync.timer` daily 20:30 Europe/Berlin (`Persistent=true`);
  `evening-gpu-sync.timer` daily 19:15 (`Persistent=true`, GPU illustrations + DB backup to Google Drive).
- Server (`sandro-hub`): `smartsignalhub-runtime.service` 24/7; `smartsignalhub-news.timer` 06:10 & 16:10 UTC.

```bash
~/workspace_tools/github_sync/run.sh --apply
# Deploy reviewed local code changes to sandro-hub:
~/workspace_tools/server_ops/deploy_server.sh
```

See [publishing details](../product/seo_and_publishing.md). These workspace tools
are local dependencies, not included in a fresh public source clone.

## Next work and research boundaries

1. Continue simulation evidence accumulation with a fixed, identified strategy.
2. Add candle charts in an isolated workspace, starting with closed candles and
   decision-time Spot/Futures signal markers; add entry/exit and TP/SL later.
3. Continue reproducible predictive research with sufficient usable history and
   frozen comparisons; keep the untouched test cohort closed until its approved stage.

Exploration has shown weak/unstable total-score relationships. This neither proves
profitability nor establishes a profitable replacement. Candidate baselines and
ablations belong in isolated research. Fix proven implementation defects, but do
not tune live weights, thresholds, permissions or TP/SL opportunistically. Keep
signal quality separate from execution costs and position management. Elapsed
months alone do not establish sample sufficiency.

Historical candidates (orderbook reweighting, RSI/MACD/ADX/rejection changes and
full trailing TP/SL) are not deployment recommendations. Exit inspection remains
inside the 15-minute cycle, not an independent one-minute monitor. Google Search
Console coverage and field performance still require account evidence; HTTP checks
alone do not establish indexing.

## Documentation maintenance

Update this guide when deployment, commands or next work changes. Keep low-level
contracts in their technical documents and link here for operational status.
Do not rewrite dated research evidence as if it described a later deployment.
[Documentation map](../platform_v2_docs.md) lists the technical references.
