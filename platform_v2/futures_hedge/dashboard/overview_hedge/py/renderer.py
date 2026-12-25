"""Render Futures Hedge overview page."""

from __future__ import annotations

import html
import json
from typing import Any
from platform_v2.shared.backend.chart_payloads import build_equity_chart_payload

from platform_v2.futures_hedge.dashboard.explanation_system import (
    load_explanation_map,
    render_explanation_anchor,
    render_explanation_host,
    render_explanation_payload,
)
from platform_v2.shared.frontend.components import (
    render_content_hero,
    render_page_head,
    render_runtime_clock_script,
    render_site_footer,
    render_site_navigation,
)


class FuturesHedgeOverviewRenderer:
    """Render the first Hedge dashboard page from replay report data."""

    def render(self, report: dict[str, Any]) -> str:
        snapshot = report.get("final_snapshot") or {}
        decision = report.get("decision_summary") or {}
        source = report.get("source") or {}
        counts = report.get("source_counts") or {}
        entries = list(report.get("entries") or report.get("accepted_entries") or [])
        reset_events = list(report.get("reset_events") or [])
        basket_rows = list(report.get("basket_chart_rows") or report.get("basket_snapshots") or [])
        snapshots_by_entry_id = {
            str(row.get("hedge_entry_id") or ""): row
            for row in basket_rows
            if isinstance(row, dict) and row.get("hedge_entry_id")
        }
        equity_history_json = json.dumps(build_equity_chart_payload(report.get("equity_chart_rows") or []), ensure_ascii=True).replace("</", "<\\/")
        basket_history_json = json.dumps(
            report.get("basket_chart_rows") or report.get("basket_snapshots") or [],
            ensure_ascii=True,
        ).replace("</", "<\\/")
        explanation_payload = render_explanation_payload(load_explanation_map())

        return f"""<!DOCTYPE html>
<html lang="en">
  <head>
{render_page_head(
    title="Bitcoin Futures Hedge Strategy & Basket PnL | Bitcoin Live Signals",
    description="Independent Bitcoin Futures Hedge simulation with LONG and SHORT basket accounting, drawdown risk metrics, and equity delta history.",
    canonical_path="/futures_hedge/dashboard/overview_hedge/index.html",
    css_href="./css/styles.css",
    extra_css_hrefs=(
        "../../../shared/frontend/charts/charts.css",
        "../../../shared/frontend/explanation_system/css/drawer.css",
    ),
    favicon_prefix="../../../public_site/",
    schema_json_ld="""      {
        "@context": "https://schema.org",
        "@graph": [
          {
            "@type": "Organization",
            "@id": "https://sandro-abashishvili.de/Bitcoin-Live-Signals/#organization",
            "name": "Bitcoin Live Signals",
            "url": "https://sandro-abashishvili.de/Bitcoin-Live-Signals/",
            "description": "Bitcoin signal tracking system with live market context, simulated Spot, Futures and Hedge strategies, and transparent runtime tracking."
          },
          {
            "@type": "WebPage",
            "@id": "https://sandro-abashishvili.de/Bitcoin-Live-Signals/futures_hedge/dashboard/overview_hedge/#webpage",
            "url": "https://sandro-abashishvili.de/Bitcoin-Live-Signals/futures_hedge/dashboard/overview_hedge/",
            "name": "Bitcoin Futures Hedge Strategy & Basket PnL | Bitcoin Live Signals",
            "description": "Independent Bitcoin Futures Hedge simulation with LONG and SHORT basket accounting, drawdown risk metrics, and equity delta history.",
            "isPartOf": {
              "@id": "https://sandro-abashishvili.de/Bitcoin-Live-Signals/#website"
            },
            "about": {
              "@id": "https://sandro-abashishvili.de/Bitcoin-Live-Signals/#organization"
            }
          }
        ]
      }""",
)}
  </head>
  <body>
    <main class="page hedge-page">
      <header class="page-chrome">
        {render_content_hero(
          title="Bitcoin Futures Hedge Strategy Dashboard",
          href="../overview_hedge/",
          intro="",
          subline="Mode: simulation | Hedge Strategy | Leverage: x5",
          note="Educational use only. Not financial advice.",
          show_runtime=True,
          show_subnav_toggle=False,
        )}
        {render_site_navigation(active_page="futures_hedge")}
      </header>

      <section class="panel section-panel capital-panel">
        <div class="panel-head">
          {self._render_panel_heading("Capital Snapshot", "hedge.capital_snapshot.panel")}
        </div>
        {self._render_capital_snapshot(snapshot=snapshot, decision=decision, counts=counts, report=report)}
      </section>

      <section class="grid grid-main">
        {self._render_basket(snapshot.get("long_basket") or {})}
        {self._render_basket(snapshot.get("short_basket") or {})}
      </section>

      <section class="panel section-panel chart-panel hedge-equity-chart-panel">
        <div class="panel-head">
          {self._render_panel_heading("Equity Δ% from Start", "hedge.equity_chart.panel")}
        </div>
        <p class="panel-intro">Hedge equity movement from starting capital across Hedge-owned timeline snapshots.</p>
        <div class="chart-shell">
          <div id="overview-equity-chart" class="chart-canvas" role="img" aria-label="Hedge equity delta chart"></div>
        </div>
      </section>

      <section class="panel section-panel">
        <div class="section-heading-row">
          {self._render_panel_heading("Reset History", "hedge.resets.panel")}
          <span class="badge neutral">{self._escape(len(reset_events))}</span>
        </div>
        <p class="panel-intro">Click any reset row to inspect Gross PnL, Exit Fees, and final LONG/SHORT basket snapshots.</p>
        {self._render_resets_table(reset_events)}
      </section>

      <section class="panel section-panel">
        <div class="section-heading-row">
          {self._render_panel_heading("Hedge Entries", "hedge.entries.panel")}
          <span class="badge neutral">{self._escape(len(entries))}</span>
        </div>
        <p class="panel-intro">Click any entry row to inspect its margin, leverage, and basket state at entry time.</p>
        {self._render_entries_table(entries, snapshots_by_entry_id)}
      </section>
    </main>

    {render_site_footer()}
    {explanation_payload}
    {render_explanation_host(asset_prefix="../../../shared/frontend/explanation_system/")}
    <script>
      window.__SSH_OVERVIEW_EQUITY__ = {equity_history_json};
      window.__SSH_HEDGE_BASKETS__ = {basket_history_json};
    </script>
    <script src="https://cdn.jsdelivr.net/npm/echarts@5.5.0/dist/echarts.min.js"></script>
    <script type="module" src="../../../shared/frontend/charts/equity_delta_chart.js?v=20261125-2"></script>
    <script type="module" src="./js/basket_pnl_charts.js?v=20261125-2"></script>
    {render_runtime_clock_script()}
    {self._render_table_script()}
  </body>
</html>
"""

    def _render_basket(self, basket: dict[str, Any]) -> str:
        side = str(basket.get("side") or "Basket")
        explanation_key = "hedge.long_basket.panel" if side == "LONG" else "hedge.short_basket.panel"
        return f"""
        <article class="panel basket basket-{self._escape(side.lower())}">
          {self._render_panel_heading(f"{side} Basket", explanation_key)}
          <div class="basket-chart-heading">
            <span>Unrealized PnL history</span>
            <small>Updated from Hedge basket snapshots</small>
          </div>
          <div class="chart-shell basket-chart-shell">
            <div id="hedge-{self._escape(side.lower())}-basket-chart" class="chart-canvas" role="img" aria-label="{self._escape(side)} basket unrealized PnL chart"></div>
          </div>
          <div class="rows">
            {self._render_row("Entries", basket.get("count"), "")}
            {self._render_row("Margin", basket.get("margin_usdt"), "USDT")}
            {self._render_row("Notional", basket.get("notional_usdt"), "USDT")}
            {self._render_row("Quantity", basket.get("quantity"), "BTC")}
            {self._render_row("Average entry", basket.get("average_entry_price"), "USDT")}
            {self._render_row("Mark price", basket.get("mark_price"), "USDT")}
            {self._render_row("Unrealized PnL", basket.get("unrealized_pnl"), "USDT")}
            {self._render_row("Entry Fees", basket.get("entry_fees_usdt"), "USDT")}
            {self._render_row("Exit Fee Estimate", basket.get("estimated_exit_fee_usdt"), "USDT")}
            {self._render_row("ROE", basket.get("roe_pct"), "%")}
          </div>
        </article>
"""

    def _render_capital_snapshot(
        self,
        *,
        snapshot: dict[str, Any],
        decision: dict[str, Any],
        counts: dict[str, Any],
        report: dict[str, Any],
    ) -> str:
        primary_items = (
            ("Starting Capital", snapshot.get("starting_capital_usdt"), "USDT", ""),
            ("Total Equity", snapshot.get("total_equity_usdt", snapshot.get("equity_usdt")), "USDT", "hedge.capital.total_equity"),
            ("Profit Vault", snapshot.get("vault_usdt", 0.0), "USDT", "hedge.capital.profit_vault"),
            ("Working Equity", snapshot.get("equity_usdt"), "USDT", "hedge.capital.working_equity"),
            ("Available Capital", snapshot.get("available_capital_usdt"), "USDT", ""),
            ("Used Margin", snapshot.get("used_margin_usdt"), "USDT", ""),
            ("Unrealized PnL", snapshot.get("unrealized_pnl_usdt"), "USDT", ""),
            ("Realized PnL", snapshot.get("realized_pnl_usdt"), "USDT", ""),
            ("LONG Realized", self._cumulative_side_realized(report, "long_basket"), "USDT", ""),
            ("SHORT Realized", self._cumulative_side_realized(report, "short_basket"), "USDT", ""),
        )
        secondary_items = (
            ("Total Fees", snapshot.get("total_fees_usdt"), "USDT", ""),
            ("Peak Capital", report.get("peak_equity_usdt"), "USDT", ""),
            ("Max Drawdown from Peak", report.get("max_drawdown_pct"), "%", "hedge.capital.max_drawdown"),
            ("Max Loss from Start", report.get("max_loss_from_start_pct"), "%", "hedge.capital.max_loss_from_start"),
            ("Entry Capacity", self._next_entry_capacity_label(decision), "", "hedge.capital.entry_capacity"),
            ("Net Exposure", self._net_exposure_label(decision), "", "hedge.capital.net_exposure"),
            ("Liquidation Risk", decision.get("liquidation_risk"), "", "hedge.capital.liquidation_risk"),
            ("Reset Count", snapshot.get("reset_count"), "", ""),
        )
        baseline = self._as_float(snapshot.get("starting_capital_usdt"))
        cards = "".join(
            self._render_metric_card(label, value, suffix, explanation_key=key, baseline=baseline)
            for label, value, suffix, key in (*primary_items, *secondary_items)
        )
        return f"""
        <div class="kpi-grid hedge-capital-grid">{cards}</div>
"""

    def _render_metric_card(
        self,
        label: str,
        value: Any,
        suffix: str,
        *,
        explanation_key: str = "",
        baseline: float | None = None,
    ) -> str:
        value_text = self._format_metric_value(label, value, suffix)
        value_class = self._value_class(label=label, value=value_text, baseline=baseline)
        label_html = self._escape(label)
        if explanation_key:
            label_html = (
                f'<span class="metric-label-with-action"><span>{label_html}</span>'
                f'{render_explanation_anchor(key=explanation_key, label_html="")}</span>'
            )
        return (
            '<div class="metric-card">'
            f"<span>{label_html}</span>"
            f'<strong class="{value_class}">{value_text}</strong>'
            "</div>"
        )

    @staticmethod
    def _render_panel_heading(title: str, explanation_key: str) -> str:
        return (
            '<h2 class="panel-title-with-action">'
            f"<span>{html.escape(title)}</span>"
            f'{render_explanation_anchor(key=explanation_key, label_html="")}'
            "</h2>"
        )

    def _render_resets_table(self, reset_events: list[Any]) -> str:
        if not reset_events:
            return '<div class="table-shell empty">No Hedge resets recorded yet.</div>'
        rows_html = []
        for idx, event in enumerate(reset_events):
            if not isinstance(event, dict):
                continue
            reset_id = event.get("reset_id") or (len(reset_events) - idx)
            detail_id = f"hedge-reset-detail-{self._escape(reset_id)}"
            reason_raw = str(event.get("reason") or "-")
            if reason_raw == "max_positions_cap":
                reason_label = "30-Pos Cap"
            elif reason_raw == "capital_required_before_next_entry":
                reason_label = "Margin Limit"
            else:
                reason_label = reason_raw
            long_b = event.get("long_basket") or {}
            short_b = event.get("short_basket") or {}
            long_cnt = int(long_b.get("count") or 0)
            short_cnt = int(short_b.get("count") or 0)
            gross_pnl = self._as_float(event.get("gross_pnl"))
            gross_class = "value-green" if gross_pnl > 0 else ("value-red" if gross_pnl < 0 else "value-muted")
            net_pnl = self._as_float(event.get("net_pnl"))
            net_class = "value-green" if net_pnl > 0 else ("value-red" if net_pnl < 0 else "value-muted")
            vault_skimmed = self._as_float(event.get("vault_skimmed_usdt"))
            vault_class = "value-green" if vault_skimmed > 0 else "value-muted"
            long_detail = (
                f"{long_cnt} @ {self._format_metric_value('Entry', long_b.get('average_entry_price'), 'USDT')} "
                f"({self._format_metric_value('PnL', long_b.get('unrealized_pnl'), 'USDT')})"
                if long_cnt
                else "0"
            )
            short_detail = (
                f"{short_cnt} @ {self._format_metric_value('Entry', short_b.get('average_entry_price'), 'USDT')} "
                f"({self._format_metric_value('PnL', short_b.get('unrealized_pnl'), 'USDT')})"
                if short_cnt
                else "0"
            )
            rows_html.append(
                f"""
              <tr class="hedge-entry-row" data-table-item data-detail-target="{detail_id}" tabindex="0" aria-expanded="false">
                <td><strong>#{self._escape(reset_id)}</strong></td>
                <td>{self._escape(event.get("time_readable") or "-")}</td>
                <td>{self._escape(reason_label)}</td>
                <td>{long_cnt} L / {short_cnt} S ({long_cnt + short_cnt})</td>
                <td>{self._format_metric_value("Mark Price", event.get("mark_price"), "USDT")}</td>
                <td><strong class="{net_class}">{self._format_metric_value("Net PnL", net_pnl, "USDT")}</strong></td>
                <td><strong class="{vault_class}">{self._format_metric_value("Vault Skimmed", vault_skimmed, "USDT")}</strong></td>
                <td>{self._format_metric_value("Cash After", event.get("cash_after_reset"), "USDT")}</td>
                <td>{self._format_metric_value("Vault Total", event.get("vault_after_reset_usdt", 0.0), "USDT")}</td>
              </tr>
              <tr id="{detail_id}" class="hedge-detail-row" hidden>
                <td colspan="9">
                  <div class="hedge-detail-grid hedge-reset-detail-grid">
                    <div class="hedge-detail-item"><span>Gross PnL</span><strong class="{gross_class}">{self._format_metric_value("Gross PnL", gross_pnl, "USDT")}</strong></div>
                    <div class="hedge-detail-item"><span>Exit Fees</span><strong class="value-red">{self._format_metric_value("Exit Fees", event.get("exit_fees_usdt"), "USDT")}</strong></div>
                    <div class="hedge-detail-item"><span>Equity Before Reset</span><strong>{self._format_metric_value("Equity Before", event.get("equity_before_reset"), "USDT")}</strong></div>
                    <div class="hedge-detail-item"><span>LONG Basket</span><strong>{long_detail}</strong></div>
                    <div class="hedge-detail-item"><span>SHORT Basket</span><strong>{short_detail}</strong></div>
                  </div>
                </td>
              </tr>"""
            )
        return f"""
        <div class="table-controls" data-table-controls="hedge-resets">
          <button type="button" class="table-control-button" data-table-prev="hedge-resets">Back</button>
          <button type="button" class="table-control-button" data-table-next="hedge-resets">Next</button>
          <label class="table-page-size-label">
            Rows
            <select class="table-page-size-select" data-table-size="hedge-resets">
              <option value="5" selected>5</option>
              <option value="10">10</option>
              <option value="25">25</option>
            </select>
          </label>
        </div>
        <div class="table-shell" tabindex="0">
          <table class="runtime-table hedge-resets-table">
            <thead>
              <tr>
                <th>#</th>
                <th>Time</th>
                <th>Reason</th>
                <th>Baskets</th>
                <th>Mark Price</th>
                <th>Net PnL</th>
                <th>Vault Skimmed</th>
                <th>Cash After</th>
                <th>Vault Total</th>
              </tr>
            </thead>
            <tbody data-table-body="hedge-resets">{"".join(rows_html)}</tbody>
          </table>
        </div>
"""

    def _render_entries_table(
        self,
        entries: list[Any],
        snapshots_by_entry_id: dict[str, dict[str, Any]] | None = None,
    ) -> str:
        if not entries:
            return '<div class="table-shell empty">No Hedge entries recorded yet.</div>'
        snap_map = snapshots_by_entry_id or {}
        rows = "".join(
            self._render_entry_row(row, snap_map.get(str(row.get("hedge_entry_id") or "")))
            for row in entries
        )
        return f"""
        <div class="table-controls" data-table-controls="hedge-entries">
          <button type="button" class="table-control-button" data-table-prev="hedge-entries">Back</button>
          <button type="button" class="table-control-button" data-table-next="hedge-entries">Next</button>
          <label class="table-page-size-label">
            Rows
            <select class="table-page-size-select" data-table-size="hedge-entries">
              <option value="5" selected>5</option>
              <option value="10">10</option>
              <option value="25">25</option>
            </select>
          </label>
        </div>
        <div class="table-shell" tabindex="0">
          <table class="runtime-table hedge-entries-table">
            <thead>
              <tr>
                <th>Time</th>
                <th>Hedge ID</th>
                <th>Side</th>
                <th>Source ID</th>
                <th>Entry</th>
                <th>Quantity</th>
                <th>Fee</th>
              </tr>
            </thead>
            <tbody data-table-body="hedge-entries">{rows}</tbody>
          </table>
        </div>
"""

    def _render_entry_row(
        self,
        row: Any,
        snapshot: dict[str, Any] | None = None,
    ) -> str:
        entry = row if isinstance(row, dict) else {}
        side = str(entry.get("side") or "").upper()
        side_class = "value-green" if side == "LONG" else ("value-red" if side == "SHORT" else "value-muted")
        entry_id = str(entry.get("hedge_entry_id") or "-")
        detail_id = f"hedge-detail-{self._escape(entry_id)}"
        snap = snapshot or {}
        long_b = snap.get("long_basket") or {}
        short_b = snap.get("short_basket") or {}
        long_summary = (
            f"{int(long_b.get('count') or 0)} @ {self._format_metric_value('Entry', long_b.get('average_entry_price'), 'USDT')}"
            if long_b.get("count")
            else "0"
        )
        short_summary = (
            f"{int(short_b.get('count') or 0)} @ {self._format_metric_value('Entry', short_b.get('average_entry_price'), 'USDT')}"
            if short_b.get("count")
            else "0"
        )
        unrealized_val = snap.get("unrealized_pnl_usdt")
        unrealized_cls = (
            "value-green" if self._as_float(unrealized_val) > 0
            else ("value-red" if self._as_float(unrealized_val) < 0 else "value-muted")
        )
        return f"""
              <tr class="hedge-entry-row" data-table-item data-detail-target="{detail_id}" tabindex="0" aria-expanded="false">
                <td>{self._escape(entry.get("time_readable") or "-")}</td>
                <td>{self._escape(entry_id)}</td>
                <td><strong class="{side_class}">{self._escape(side or "-")}</strong></td>
                <td>{self._escape(entry.get("source_position_id") or "-")}</td>
                <td><strong>{self._format_metric_value("Entry", entry.get("entry_price"), "USDT")}</strong></td>
                <td>{self._format_metric_value("Quantity", entry.get("quantity"), "BTC")}</td>
                <td><strong class="value-red">{self._format_metric_value("Fee", entry.get("entry_fee_usdt"), "USDT")}</strong></td>
              </tr>
              <tr id="{detail_id}" class="hedge-detail-row" hidden>
                <td colspan="7">
                  <div class="hedge-detail-grid">
                    <div class="hedge-detail-item"><span>Margin</span><strong>{self._format_metric_value("Margin", entry.get("margin_usdt"), "USDT")}</strong></div>
                    <div class="hedge-detail-item"><span>Notional</span><strong>{self._format_metric_value("Notional", entry.get("notional_usdt"), "USDT")}</strong></div>
                    <div class="hedge-detail-item"><span>Leverage</span><strong>{self._escape(entry.get("leverage") or 5)}x</strong></div>
                    <div class="hedge-detail-item"><span>Reset Cycle</span><strong>#{self._escape(snap.get("reset_count", "-"))}</strong></div>
                    <div class="hedge-detail-item"><span>Total Equity (at entry)</span><strong>{self._format_metric_value("Total Equity", snap.get("equity_usdt"), "USDT")}</strong></div>
                    <div class="hedge-detail-item"><span>Profit Vault</span><strong class="value-green">{self._format_metric_value("Profit Vault", snap.get("vault_usdt", 0.0), "USDT")}</strong></div>
                    <div class="hedge-detail-item"><span>Working Equity</span><strong>{self._format_metric_value("Working Equity", snap.get("working_equity_usdt", snap.get("equity_usdt")), "USDT")}</strong></div>
                    <div class="hedge-detail-item"><span>Available Capital</span><strong>{self._format_metric_value("Available Capital", snap.get("available_capital_usdt"), "USDT")}</strong></div>
                    <div class="hedge-detail-item"><span>Used Margin</span><strong>{self._format_metric_value("Used Margin", snap.get("used_margin_usdt"), "USDT")}</strong></div>
                    <div class="hedge-detail-item"><span>Unrealized PnL</span><strong class="{unrealized_cls}">{self._format_metric_value("Unrealized PnL", unrealized_val, "USDT")}</strong></div>
                    <div class="hedge-detail-item"><span>LONG Basket</span><strong>{long_summary}</strong></div>
                    <div class="hedge-detail-item"><span>SHORT Basket</span><strong>{short_summary}</strong></div>
                  </div>
                </td>
              </tr>
"""

    @staticmethod
    def _render_table_script() -> str:
        return """
    <script>
      (() => {
        const initTable = (name) => {
          const body = document.querySelector(`[data-table-body="${name}"]`);
          if (!body) return;

          const rows = Array.from(body.querySelectorAll('[data-table-item]'));
          const prev = document.querySelector(`[data-table-prev="${name}"]`);
          const next = document.querySelector(`[data-table-next="${name}"]`);
          const size = document.querySelector(`[data-table-size="${name}"]`);
          let page = 0;

          const closeAllDetails = () => {
            rows.forEach((row) => {
              row.setAttribute("aria-expanded", "false");
              const targetId = row.getAttribute("data-detail-target");
              const detail = targetId ? document.getElementById(targetId) : null;
              if (detail) detail.hidden = true;
            });
          };

          const toggleDetail = (row) => {
            const targetId = row.getAttribute("data-detail-target");
            const detail = targetId ? document.getElementById(targetId) : null;
            if (!detail) return;
            const willOpen = detail.hidden;
            detail.hidden = !willOpen;
            row.setAttribute("aria-expanded", willOpen ? "true" : "false");
          };

          rows.forEach((row) => {
            row.addEventListener("click", () => toggleDetail(row));
            row.addEventListener("keydown", (event) => {
              if (event.key === "Enter" || event.key === " ") {
                event.preventDefault();
                toggleDetail(row);
              }
            });
          });

          const getPageSize = () => Number(size?.value || 5);
          const render = () => {
            const pageSize = getPageSize();
            const pageCount = Math.max(1, Math.ceil(rows.length / pageSize));
            page = Math.min(page, pageCount - 1);
            const start = page * pageSize;
            const end = start + pageSize;

            closeAllDetails();
            rows.forEach((row, index) => {
              row.hidden = index < start || index >= end;
            });

            if (prev) prev.disabled = page <= 0;
            if (next) next.disabled = page >= pageCount - 1;
          };

          prev?.addEventListener("click", () => {
            page = Math.max(0, page - 1);
            render();
          });

          next?.addEventListener("click", () => {
            page += 1;
            render();
          });

          size?.addEventListener("change", () => {
            page = 0;
            render();
          });

          render();
        };

        initTable("hedge-resets");
        initTable("hedge-entries");
      })();
    </script>
"""

    def _render_row(self, label: str, value: Any, suffix: str) -> str:
        value_text = self._format_metric_value(label, value, suffix)
        value_class = self._value_class(label=label, value=value_text)
        return f"""
            <div class="row">
              <span>{self._escape(label)}</span>
              <strong class="{value_class}">{value_text}</strong>
            </div>
"""

    def _net_exposure_label(self, decision: dict[str, Any]) -> str:
        side = str(decision.get("net_exposure_side") or "FLAT")
        exposure = decision.get("net_exposure_usdt")
        return f"{side} {self._format_metric_value('Net Exposure', exposure, 'USDT')}" if side != "FLAT" else "FLAT"

    def _side_imbalance_label(self, decision: dict[str, Any]) -> str:
        side = str(decision.get("side_imbalance_side") or "FLAT")
        ratio = self._as_float(decision.get("side_imbalance_ratio"))
        if side in {"FLAT", "BALANCED"}:
            return side
        if ratio >= 999:
            return f"{side} ONE-SIDED"
        return f"{side} {self._format_number(ratio)}x"

    def _next_entry_capacity_label(self, decision: dict[str, Any]) -> str:
        can_open = bool(decision.get("can_open_next_entry"))
        remaining = self._format_count(decision.get("entries_until_capital_exhaustion_estimate"))
        label = "YES" if can_open else "NO"
        return f"{label} | {remaining} LEFT"

    def _format_metric_value(self, label: str, value: Any, suffix: str) -> str:
        if value in (None, ""):
            return "-"
        normalized_label = label.lower()
        if suffix == "%":
            text = self._format_percent(value)
        elif suffix == "" and any(
            token in normalized_label
            for token in (
                "entries",
                "events",
                "reset count",
                "accepted",
                "skipped",
            )
        ):
            text = self._format_count(value)
        else:
            text = self._format_number(value)
        if suffix == "x":
            return f"{text}x"
        if suffix:
            return f"{self._escape(text)} {self._escape(suffix)}"
        return self._escape(text)

    @classmethod
    def _cumulative_side_realized(cls, report: dict[str, Any], basket_key: str) -> float:
        total = 0.0
        for event in report.get("reset_events") or []:
            if not isinstance(event, dict):
                continue
            basket = event.get(basket_key) or {}
            gross = cls._as_float(basket.get("unrealized_pnl"))
            fees = cls._as_float(basket.get("entry_fees_usdt")) + cls._as_float(basket.get("estimated_exit_fee_usdt"))
            total += gross - fees
        return round(total, 2)

    @staticmethod
    def _value_class(*, label: str, value: str, baseline: float | None = None) -> str:
        normalized_label = label.lower()
        normalized_value = value.upper()
        if normalized_label in {"long realized", "short realized"}:
            number = FuturesHedgeOverviewRenderer._as_float(normalized_value)
            if number > 0:
                return "value-green"
            if number < 0:
                return "value-red"
            return "value-muted"
        if normalized_label == "profit vault":
            number = FuturesHedgeOverviewRenderer._as_float(normalized_value)
            return "value-green" if number > 0 else "value-muted"
        if normalized_label in {"total equity", "working equity", "open equity", "if closed now"} and baseline is not None and baseline > 0:
            number = FuturesHedgeOverviewRenderer._as_float(normalized_value)
            if number > baseline:
                return "value-green"
            if number < baseline:
                return "value-red"
            return "value-muted"
        if normalized_value == "YES":
            return "value-green"
        if normalized_value == "NO":
            return "value-red"
        if normalized_label == "entry capacity":
            return "value-green" if normalized_value.startswith("YES") else "value-red"
        if normalized_label == "liquidation risk":
            if normalized_value == "HIGH":
                return "value-red"
            if normalized_value in {"MEDIUM", "ELEVATED"}:
                return "value-amber"
            if normalized_value == "LOW":
                return "value-green"
            return "value-muted"
        if normalized_label == "peak capital" and baseline is not None and baseline > 0:
            number = FuturesHedgeOverviewRenderer._as_float(normalized_value)
            if number > baseline:
                return "value-green"
            if number < baseline:
                return "value-red"
            return "value-muted"
        if normalized_label == "lowest capital" and baseline is not None and baseline > 0:
            number = FuturesHedgeOverviewRenderer._as_float(normalized_value)
            if number < baseline:
                return "value-red"
            if number > baseline:
                return "value-green"
            return "value-muted"
        if "SHORT" in normalized_value:
            return "value-red"
        if "LONG" in normalized_value:
            return "value-green"
        if normalized_label == "available capital":
            return "value-amber"
        if normalized_label in {"used margin", "margin used"}:
            return "value-amber"
        if normalized_label == "danger distance":
            number = FuturesHedgeOverviewRenderer._as_float(normalized_value)
            if number <= 10:
                return "value-red"
            if number <= 30:
                return "value-amber"
            return "value-green"
        if any(token in normalized_label for token in ("pnl", "roe", "return", "profit", "run-up")):
            stripped = normalized_value.replace("USDT", "").replace("%", "").replace(",", "").strip()
            try:
                number = float(stripped)
            except ValueError:
                return "value-muted"
            if number > 0:
                return "value-green"
            if number < 0:
                return "value-red"
        if "drawdown" in normalized_label or normalized_label == "max loss from start":
            return "value-red"
        if "fee" in normalized_label and "cash" not in normalized_label:
            return "value-red"
        return "value-muted"

    @staticmethod
    def _as_float(value: Any) -> float:
        text = str(value or "").replace("USDT", "").replace("%", "").replace(",", "").strip()
        try:
            return float(text or 0.0)
        except ValueError:
            return 0.0

    @staticmethod
    def _format_number(value: Any) -> str:
        try:
            number = float(value)
        except (TypeError, ValueError):
            return str(value)
        if abs(number) >= 1000:
            return f"{number:,.2f}"
        if abs(number) >= 1:
            return f"{number:.2f}"
        return f"{number:.8f}".rstrip("0").rstrip(".")

    @staticmethod
    def _format_count(value: Any) -> str:
        try:
            number = float(value)
        except (TypeError, ValueError):
            return str(value)
        return str(int(number))

    @staticmethod
    def _format_percent(value: Any) -> str:
        try:
            number = float(value)
        except (TypeError, ValueError):
            return str(value)
        return f"{number:,.2f}"

    @staticmethod
    def _escape(value: Any) -> str:
        return html.escape(str(value))
