# Frontend Pages

Status: `active baseline - updated 2026-12-27`

Created: `2026-05-19`

Author: Codex

Purpose: Current frontend page map and page responsibilities.

## Public Site

```text
platform_v2/public_site/index.html
platform_v2/public_site/about/
platform_v2/public_site/news/
platform_v2/public_site/resources/
platform_v2/public_site/assets/
platform_v2/public_site/sitemap.xml
platform_v2/public_site/robots.txt
```

## Spot Dashboard

```text
platform_v2/spot/dashboard/overview_spot/     (tab: Signals)
platform_v2/spot/dashboard/chart_spot/        (tab: Chart · live BTCUSDT candlesticks)
platform_v2/spot/dashboard/portfolio/
platform_v2/spot/dashboard/trade_outcomes/
platform_v2/spot/dashboard/strategy_edge/
platform_v2/spot/dashboard/orderbook/
```

## Futures Dashboard

```text
platform_v2/futures/dashboard/overview_futures/     (tab: Signals)
platform_v2/futures/dashboard/chart_futures/        (tab: Chart · live BTCUSDT candlesticks)
platform_v2/futures/dashboard/portfolio_futures/
platform_v2/futures/dashboard/trade_outcomes_futures/
platform_v2/futures/dashboard/strategy_edge_futures/
platform_v2/futures/dashboard/orderbook_futures/
```

## Futures Hedge Dashboard

```text
platform_v2/futures_hedge/dashboard/overview_hedge/
```

## Rule

The architectural rule is that pages display prepared metrics and do not
compute trading truth. The Hedge builder now delegates report selection and
equity statistics to a backend content service in the local checkout. The
deployment boundary is recorded under **Hedge content ownership** below.

## Page Responsibilities

Signals (`overview_spot` / `overview_futures`): human-first Live Signal hero card (`ACTIVE`, `FILTERED`, `MONITORING`), Entry/TP/SL with `%` and visual Risk:Reward bar, `Open Live Chart →` CTA, `Timeframe Context` with alignment badge, and `Equity Δ% from Start`.

Chart (`chart_spot` / `chart_futures`): interactive TradingView `Lightweight Charts` BTCUSDT candlestick chart (`5m/15m/1h/4h/1d`, `EMA 20/50/200`, `Vol`, Binance-style left drawing rail + Style Bar, Spotlight `Position Box` on click, collapsible 5-row paginated positions table, and silent 15m cycle-aligned `HEAD` auto-refresh preserving zoom and drawings). Shared widget lives in `platform_v2/shared/frontend/charts/live_candle_chart/`.

Portfolio: open/closed positions, capital snapshot, expandable row details.

Trade Outcomes: executed trade outcomes and trade-level gate effectiveness.

Strategy Edge: signal/theoretical activity and strategy-level gate effectiveness.

Orderbook: orderflow/orderbook context.

Futures Hedge: independent stateful Hedge account overview with 18-card Capital Snapshot (Total Equity, Profit Vault, Working Equity, LONG/SHORT Realized), LONG/SHORT basket detail, Reset History (paginated & expandable), and Hedge Entries (paginated & expandable) with explanation_system tooltips.

About/News/Resources/Home: public/static product and content pages (including `/about/` project overview, roadmap, and risk disclosure). Home also exposes
the Telegram bot and Mr.B AI representative as optional product-assistance
entry points.

## Shared Frontend Infrastructure

Shared frontend helpers:

```text
platform_v2/shared/frontend/components/py/
platform_v2/shared/frontend/components/css/
platform_v2/shared/frontend/charts/
```

Shared helpers render:

- page head/meta/OG tags
- global navigation
- dashboard subnavigation
- runtime clock strip + 15m cycle-aligned `HEAD` auto-refresh (`runtime_clock.py`, skips Chart pages)
- site footer
- metric formatting

The shared footer includes the developer Portfolio beside the social links.
This footer is rendered into Spot, Futures, Hedge, News, and Resources pages;
the public Home footer mirrors the same link list.

Futures-only dashboard chrome lives in:

```text
platform_v2/futures/dashboard/components/
```

Use it only for Futures-specific runtime presentation such as the Futures hero that reads `futures_metrics`. Generic CSS, chart scripts, footer, page head, and metric formatting must stay in `platform_v2/shared/frontend/`.

Futures Hedge currently reuses shared frontend CSS/helpers and should follow the same table/control conventions as Futures dashboards.

Spot lifecycle metadata in the shared hero reads the latest `metrics` document
through the Spot runtime store. It must not scan compatibility JSON folders,
because SQLite is the canonical runtime source.

Futures Trade Outcomes and Strategy Edge pair each gate chart with one
directional gate table inside the same responsive card. Desktop uses two
columns; mobile stacks chart/table, then chart/table, matching the Spot reading
order.

## Navigation

Global navigation:

```text
Home
Spot
Futures
Hedge
News
Resources
```

Spot/Futures dashboard subnavigation:

```text
Signals
Chart
Portfolio
Trade
Strategy
Orderbook
```

Subnavigation exists only on Spot/Futures dashboard pages, not on News/Resources/Home.
Futures Hedge currently has one Overview page, so it uses only global navigation.

## Explanation System

Spot, Futures and Hedge have explanation systems:

```text
platform_v2/spot/dashboard/explanation_system/
platform_v2/futures/dashboard/explanation_system/
platform_v2/futures_hedge/dashboard/explanation_system/
```

The Hedge renderer loads its explanation map and embeds the explanation
payload, anchors and shared drawer host. Shared drawer assets live under
`platform_v2/shared/frontend/explanation_system/`.

Use this for page-specific terms such as:

- Theoretical Open
- Theoretical TP
- Theoretical SL
- Entry Status
- Main Blocker
- Gate Effectiveness

## Public Metadata

`render_page_head` provides canonical URLs, Open Graph tags, Twitter card tags, theme color, favicon links, and optional JSON-LD schema.

Social sharing should use the shared page-head path rather than one-off metadata.

## Frontend Allowed Behavior

Allowed:

- pagination
- row expand/collapse
- visible-row filtering
- dropdown UI
- formatting/display classes
- mobile menu interaction

Not allowed:

- calculating PnL
- calculating fees
- calculating win rate
- calculating gate effectiveness
- rebuilding missing backend reports
- deciding permission/trading truth

## Page Ownership

Frontend page builders may assemble display payloads from prepared runtime families and backend content services. They must not invent trading/accounting values.

Spot page ownership:

| Page | Builder | Backend/content service | Runtime source |
| --- | --- | --- | --- |
| Home | `platform_v2/public_site/index.html` | static/shared frontend helpers | static page |
| News | `platform_v2/public_site/news/` | news pipeline builders | generated/static news content |
| Resources | `platform_v2/public_site/resources/py/page_builder.py` | shared frontend helpers | static curated content |
| Overview | `platform_v2/spot/dashboard/overview_spot/py/page_builder.py` | `OverviewPageContentService`, grouped payload helpers | `signals`, `denied_entries`, `orders`, `positions`, `metrics`, `daily_summaries` |
| Portfolio | `platform_v2/spot/dashboard/portfolio/py/page_builder.py` | `PortfolioPageContentService`, grouped payload helpers | `metrics`, `positions`, `orders` |
| Trade | `platform_v2/spot/dashboard/trade_outcomes/py/page_builder.py` | `StrategyPageContentService`, Spot strategy effectiveness services | `signals`, `metrics`, latest deduped `positions` |
| Strategy | `platform_v2/spot/dashboard/strategy_edge/py/page_builder.py` | `StrategyPageContentService`, `StrategyActivityPageContentService` | `signals`, `denied_entries`, `metrics` |
| Orderbook | `platform_v2/spot/dashboard/orderbook/py/page_builder.py` | `OrderbookPageContentService` | Market SQLite: Binance / crypto / spot / `orderflow` / BTCUSDT / 15m; compatibility reader fallback uses `orderflow/BTCUSDT/15m.json` |

Futures page ownership:

| Page | Builder | Backend/content service | Runtime source |
| --- | --- | --- | --- |
| Overview | `platform_v2/futures/dashboard/overview_futures/py/page_builder.py` | grouped payload helpers, Futures strategy content | `futures_metrics`, `futures_signals`, `futures_strategy_gate_effectiveness_reports` |
| Portfolio | `platform_v2/futures/dashboard/portfolio_futures/py/page_builder.py` | `PortfolioPageContentService`, grouped payload helpers | `futures_metrics`, `futures_positions`, `futures_orders` |
| Trade | `platform_v2/futures/dashboard/trade_outcomes_futures/py/page_builder.py` | `StrategyPageContentService`, grouped payload helpers | `futures_metrics`, `futures_signals`, `futures_position_events`, `futures_trade_gate_effectiveness_reports` |
| Strategy | `platform_v2/futures/dashboard/strategy_edge_futures/py/page_builder.py` | `StrategyPageContentService`, `StrategyActivityPageContentService` | `futures_signals`, `futures_denied_entries`, `futures_metrics`, `futures_strategy_gate_effectiveness_reports` |
| Orderbook | `platform_v2/futures/dashboard/orderbook_futures/py/page_builder.py` | `OrderbookPageContentService` | Market SQLite: Binance / crypto / futures / `orderflow` / BTCUSDT / 15m; compatibility reader fallback uses `orderflow_futures/BTCUSDT/orderflow_15m.json` |

Futures Hedge page ownership:

| Page | Builder | Backend/content service | Runtime source |
| --- | --- | --- | --- |
| Overview | `platform_v2/futures_hedge/dashboard/overview_hedge/py/page_builder.py` | `FuturesHedgeOverviewContentService`, backend replay fallback | Hedge families in `smartsignalhub_trading.sqlite3`, sourced from Futures `OPENED` position events |

## Ownership Rule

If a page needs a metric that is not present in its runtime source, fix the backend content service or runtime report first.

Do not add frontend-side calculations for:

- net PnL
- gross PnL
- fees
- ROE
- win rate
- gate effectiveness
- theoretical TP/SL/open totals
- equity risk/performance statistics such as drawdown

## Hedge content ownership — local refactor 2026-10-08

`futures_hedge/services/overview_content.py` owns ledger loading, latest summary
selection, entry sorting, capital requirements, equity statistics and chart
payload preparation. Missing summaries or summaries without both basket
dictionaries delegate to `FuturesHedgeReplayService().build_report()` in this
backend service. The page builder consumes `build_page_content()`, renders HTML
and stores the page. It accepts an injected content service for isolated tests.

At the responsibility-transfer checkpoint, payloads and calculations were
preserved. Validation passed nine
focused tests (eight new boundary/content tests and one existing replay test),
ten complete payload comparisons against the pre-refactor builder and seven
rendered HTML comparisons on isolated fixtures. No live database or generated
dashboard was rebuilt during validation.

The related Hedge runtime diagnostics, backend architecture checks and Futures
cycle guards also passed: 16 tests total in the focused pytest run.

The subsequent 2026-10-08 metric update defines `max_drawdown_pct` as the largest
chronological decline from an earlier equity peak, including starting capital
as the initial peak. `max_loss_from_start_pct` separately measures loss below
starting capital. The shared Hedge backend helper in `services/equity_risk.py`
is used by replay and legacy-summary reconstruction in overview content. A
versioned replay summary is authoritative for the displayed risk values; the
entry-time basket chart can be sparser than cycle equity history. Both values
are displayed as **Max
Drawdown from Peak** and **Max Loss from Start**, with explanation drawers.

For equity 1000, 1500, 1200, the values are 20% and 0% respectively. Missing or
nonfinite observations are excluded, while genuine zero/negative equity counts.
Reports and new summaries carry `drawdown_definition = peak_to_trough_v1`.
Without usable history, an old unversioned summary's `max_drawdown_pct` is read
only as loss from start; peak drawdown remains unknown. Historical rows are not
rewritten merely to change the name.

A controlled pinned release containing only five changed Hedge Python files
was activated on 2026-10-08. Spot/Futures source and configuration and the
original research activation epoch were preserved. See the
[operating guide](../operations/runbook.md) for deployment evidence.

## Publication identity

The public base is `https://livetradingsignals.de/`. Dashboard paths retain their subsystem prefix. Canonical, Open Graph URL and JSON-LD page identity must agree with this final path. Public root-level Spot dashboard aliases are retired. See [SEO/publishing](seo_and_publishing.md).
