"""Render Futures Overview page from normalized payload data."""

from __future__ import annotations

import html
import json
from typing import Any
from platform_v2.shared.backend.chart_payloads import build_equity_chart_payload

from platform_v2.futures.dashboard.explanation_system import (
    render_explanation_anchor,
    render_explanation_host,
    render_explanation_payload,
)
from platform_v2.futures.dashboard.components import render_futures_runtime_hero
from platform_v2.shared.frontend.components import (
    metric_value_class,
    render_page_head,
    render_runtime_clock_script,
    render_site_footer,
    render_site_navigation,
)

from .explanations import build_overview_explanations


class OverviewFuturesPageRenderer:
    """Render the Futures Overview page from a prepared payload."""

    def render(self, payload: dict[str, Any]) -> str:
        metrics_history_json = json.dumps(build_equity_chart_payload(payload.get("equity_chart_rows") or []), ensure_ascii=True).replace("</", "<\\/")
        profile = payload.get("profile") or {}
        explanation_payload = render_explanation_payload(build_overview_explanations(payload))

        return f"""<!DOCTYPE html>
<!-- ssh-generator: overview_futures.py.renderer.v2026-04-18e -->
<html lang="en">
  <head>
{render_page_head(
    title="Bitcoin Futures Long/Short Signals & Execution | Bitcoin Live Signals",
    description="Live Bitcoin Futures LONG/SHORT signals with multi-timeframe context, Entry/TP/SL gates, simulated execution metrics, and equity history.",
    canonical_path="/futures/dashboard/overview_futures/index.html",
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
            "@id": "https://livetradingsignals.de/#organization",
            "name": "Bitcoin Live Signals",
            "url": "https://livetradingsignals.de/",
            "description": "Bitcoin signal tracking system with live market context, simulated Spot, Futures and Hedge strategies, and transparent runtime tracking."
          },
          {
            "@type": "WebPage",
            "@id": "https://livetradingsignals.de/futures/dashboard/overview_futures/#webpage",
            "url": "https://livetradingsignals.de/futures/dashboard/overview_futures/",
            "name": "Bitcoin Futures Long/Short Signals & Execution | Bitcoin Live Signals",
            "description": "Live Bitcoin Futures LONG/SHORT signals with multi-timeframe context, Entry/TP/SL gates, simulated execution metrics, and equity history.",
            "isPartOf": {
              "@id": "https://livetradingsignals.de/#website"
            },
            "about": {
              "@id": "https://livetradingsignals.de/#organization"
            }
          }
        ]
      }""",
)}
  </head>
  <body>
    <main class="page">
      <header class="page-chrome">
        {self._render_hero(profile=profile)}
        {self._render_navigation()}
      </header>

      <section class="grid">
        <article class="panel overview-primary-panel">
          <div class="panel-head">{self._render_panel_heading("Live Signal", "overview.primary_signal.panel")}</div>
          {self._render_primary_signal(payload)}
        </article>

        <article class="panel overview-context-panel">
          <div class="panel-head chart-head-with-stats">
            {self._render_panel_heading("Timeframe Context", "overview.signal_context.panel")}
            {self._render_timeframe_alignment_badge(payload)}
          </div>
          <p class="panel-intro">Fast, primary, and higher-timeframe context in one view.</p>
          <div class="timeframe-grid overview-timeframe-grid">
            {self._render_timeframe_cards(payload)}
          </div>
        </article>

        <article class="panel overview-compact-chart-panel chart-panel">
          <div class="panel-head chart-head-with-stats">
            {self._render_panel_heading("Equity Δ% from Start", "overview.equity_chart.panel")}
            {self._render_equity_summary_chips(payload)}
          </div>
          <p class="panel-intro">Equity drift from starting capital across recorded daily metric snapshots.</p>
          <div class="chart-shell">
            <div id="overview-equity-chart" class="chart-canvas" role="img" aria-label="Equity delta chart"></div>
          </div>
        </article>
      </section>
    </main>

    {render_site_footer()}
    {explanation_payload}
    {render_explanation_host(base_prefix="../")}
    <script>window.__SSH_OVERVIEW_EQUITY__ = {metrics_history_json};</script>
    <script src="https://cdn.jsdelivr.net/npm/echarts@5.5.0/dist/echarts.min.js"></script>
    <script type="module" src="../../../shared/frontend/charts/equity_delta_chart.js?v=20261125-2"></script>
    {render_runtime_clock_script()}
  </body>
</html>
"""

    @staticmethod
    def _escape(value: Any) -> str:
        return html.escape(str(value))

    @staticmethod
    def _value_class(value: Any, *, kind: str = "generic") -> str:
        return metric_value_class(value, kind=kind)

    @staticmethod
    def _render_panel_heading(title: str, explanation_key: str) -> str:
        return (
            f'<h2 class="panel-title-with-action"><span>{html.escape(title)}</span>'
            f'{render_explanation_anchor(key=explanation_key, label_html="")}</h2>'
        )

    def _strong(self, value: Any, *, kind: str = "generic") -> str:
        klass = self._value_class(value, kind=kind)
        safe = self._escape(value if value not in (None, "") else "—")
        if klass:
            return f'<strong class="{klass}">{safe}</strong>'
        return f"<strong>{safe}</strong>"

    def _render_metric_cards(self, items: list[dict[str, Any]]) -> str:
        parts: list[str] = []
        for item in items:
            label = str(item.get("label", "—"))
            value_html = self._strong(item.get("value", "—"), kind=str(item.get("kind") or "generic"))
            label_html = f"<span>{self._escape(label)}</span>"
            card_class = "metric-card"
            if label == "Entry Status":
                label_html = (
                    '<span class="metric-label-with-action">'
                    f"<span>{self._escape(label)}</span>"
                    f"{render_explanation_anchor(key='overview.primary_signal.entry_status', label_html='')}"
                    "</span>"
                )
                card_class = "metric-card metric-card-entry-status"
            elif label in {"Force Close", "Force Close Events"}:
                label_html = (
                    '<span class="metric-label-with-action">'
                    f"<span>{self._escape(label)}</span>"
                    f"{render_explanation_anchor(key='overview.trade_outcomes_snapshot.force_close', label_html='')}"
                    "</span>"
                )
            parts.append(f'<div class="{card_class}">{label_html}{value_html}</div>')
        return "".join(parts)

    def _render_primary_signal(self, payload: dict[str, Any]) -> str:
        signal = payload.get("latest_signal") or {}
        order = payload.get("latest_order") or {}
        denied = payload.get("latest_denied_entry") or {}
        setup = signal.get("theoretical_setup") or {}

        side = str(signal.get("selected_direction") or signal.get("side") or "NO_SIGNAL").upper()
        if side == "BUY":
            side = "LONG"
        elif side == "SELL":
            side = "SHORT"
        price = signal.get("snapshot_price")
        if price in (None, ""):
            price = setup.get("entry_price")
        if price in (None, ""):
            price = denied.get("entry_price")
        if price in (None, ""):
            price = payload.get("latest_market_price")
        is_active = side in {"LONG", "SHORT"}
        entry = (order.get("entry_price") if order.get("status") == "FILLED" else setup.get("entry_price")) if is_active else None
        tp = (order.get("take_profit") if order.get("status") == "FILLED" else setup.get("take_profit")) if is_active else None
        sl = (order.get("stop_loss") if order.get("status") == "FILLED" else setup.get("stop_loss")) if is_active else None

        def _fmt_usd(val: Any) -> str:
            if val in (None, ""):
                return "—"
            try:
                return f"${float(val):,.2f}"
            except (TypeError, ValueError):
                return f"${self._fmt(val)}"

        price_str = _fmt_usd(price)
        entry_str = _fmt_usd(entry)
        tp_str = _fmt_usd(tp)
        sl_str = _fmt_usd(sl)

        def _to_f(val: Any) -> float | None:
            try:
                return float(val)
            except (TypeError, ValueError):
                return None

        entry_f, tp_f, sl_f = _to_f(entry), _to_f(tp), _to_f(sl)
        rr_bar_html = ""
        tp_pct_tag = ""
        sl_pct_tag = ""
        if is_active and entry_f and tp_f and sl_f and entry_f > 0:
            tp_pct = ((tp_f - entry_f) / entry_f) * 100.0
            sl_pct = ((sl_f - entry_f) / entry_f) * 100.0
            risk = abs(entry_f - sl_f)
            reward = abs(tp_f - entry_f)
            rr = reward / risk if risk > 0 else 0.0
            total = risk + reward
            risk_w = max(16.0, min(70.0, (risk / total) * 100.0)) if total > 0 else 33.0
            reward_w = 100.0 - risk_w
            tp_pct_tag = f" ({tp_pct:+.2f}%)"
            sl_pct_tag = f" ({sl_pct:+.2f}%)"
            rr_bar_html = f"""
          <div class="signal-rr-wrap" aria-label="Risk to reward plan">
            <div class="signal-rr-labels">
              <span class="value-red">Risk -{abs(sl_pct):.2f}%</span>
              <span class="signal-rr-chip">R:R <strong>1 : {rr:.2f}</strong></span>
              <span class="value-green">Target +{abs(tp_pct):.2f}%</span>
            </div>
            <div class="signal-rr-track">
              <span class="signal-rr-risk" style="width:{risk_w:.1f}%"></span>
              <span class="signal-rr-entry-pin" title="Entry"></span>
              <span class="signal-rr-reward" style="width:{reward_w:.1f}%"></span>
            </div>
          </div>"""

        summary_text = ""
        if order.get("status") == "FILLED":
            entry_status = "Opened"
            status_class = "value-green"
            state_cls = "signal-state-buy" if side == "LONG" else "signal-state-short"
            pill_label = f"ACTIVE {side} SIGNAL"
        elif denied and is_active:
            entry_status = "Skipped by Risk Filter"
            status_class = "value-amber"
            state_cls = "signal-state-filtered"
            pill_label = f"FILTERED · {side} SKIPPED"
        elif side == "NO_SIGNAL":
            entry_status = "Waiting (Logic Filter)"
            status_class = "value-muted"
            state_cls = "signal-state-standby"
            pill_label = "MONITORING · NO SIGNAL"
            summary_text = "Scanning 15m candles automatically every 15 minutes."
        else:
            entry_status = "No Action"
            status_class = "value-muted"
            state_cls = "signal-state-standby"
            pill_label = "MONITORING · NO SIGNAL"
            summary_text = "Scanning 15m candles automatically every 15 minutes."

        def _clean_ts(val: Any) -> str:
            s = str(val or "").strip()
            if not s:
                return "—"
            s = s.replace("T", " ").rstrip("Z")
            return f"{s[:16]} UTC" if len(s) >= 16 else s

        updated_time = self._escape(
            _clean_ts(
                order.get("time_readable")
                or signal.get("decision_time")
                or signal.get("candle_close_time")
            )
        )
        summary_html = f'\n              <p class="signal-hero-summary">{self._escape(summary_text)}</p>' if summary_text else ""
        entry_expl = render_explanation_anchor(key="overview.primary_signal.entry_status", label_html="")

        if is_active:
            plan_html = f"""
          <div class="signal-plan-grid">
            <div class="signal-plan-cell"><span>Execution Entry</span><strong>{self._escape(entry_str)}</strong></div>
            <div class="signal-plan-cell"><span>Take Profit</span><strong class="value-green">{self._escape(tp_str)}<small>{self._escape(tp_pct_tag)}</small></strong></div>
            <div class="signal-plan-cell"><span>Stop Loss</span><strong class="value-red">{self._escape(sl_str)}<small>{self._escape(sl_pct_tag)}</small></strong></div>
            <div class="signal-plan-cell">
              <span class="metric-label-with-action"><span>Entry Status</span>{entry_expl}</span>
              <strong class="{status_class}">{self._escape(entry_status)}</strong>
            </div>
          </div>
          {rr_bar_html}"""
        else:
            plan_html = f"""
          <div class="signal-standby-bar">
            <div class="signal-standby-item">
              <span>Trade Plan</span>
              <strong class="value-muted">Standby — no active target or stop</strong>
            </div>
            <div class="signal-standby-item">
              <span class="metric-label-with-action"><span>Entry Status</span>{entry_expl}</span>
              <strong class="{status_class}">{self._escape(entry_status)}</strong>
            </div>
          </div>"""

        return f"""
        <div class="signal-hero-card {state_cls}">
          <div class="signal-hero-top">
            <div class="signal-hero-status">
              <span class="signal-status-pill"><span class="signal-pill-dot" aria-hidden="true"></span>{self._escape(pill_label)}</span>{summary_html}
            </div>
            <div class="signal-hero-price">
              <span class="signal-price-label">BTC / USDT · 5x</span>
              <strong class="signal-price-value">{self._escape(price_str)}</strong>
            </div>
          </div>
          {plan_html}
          <div class="signal-meta-footer">
            <div class="signal-meta-times">
              <span>Updated: <strong>{updated_time}</strong></span>
            </div>
            <div class="signal-meta-links">
              <a class="signal-cta-chart" href="../chart_futures/">Open Live Chart →</a>
              <a class="panel-note-link" href="../portfolio_futures/">Portfolio →</a>
              <a class="panel-note-link" href="../strategy_edge_futures/">Strategy Edge →</a>
            </div>
          </div>
        </div>"""

    @staticmethod
    def _render_timeframe_alignment_badge(payload: dict[str, Any]) -> str:
        cards = payload.get("timeframe_context_cards") or []
        bulls = sum(1 for c in cards if str(c.get("signal") or "").upper() in {"BUY", "LONG"})
        bears = sum(1 for c in cards if str(c.get("signal") or "").upper() in {"SELL", "SHORT"})
        total = len(cards) or 3
        if bulls > bears and bulls >= 2:
            cls, text = "tf-align-bull", f"{bulls}/{total} Bullish · Momentum building"
        elif bears > bulls and bears >= 2:
            cls, text = "tf-align-bear", f"{bears}/{total} Bearish · Downside pressure"
        elif bulls == 1 and bears == 0:
            cls, text = "tf-align-neutral", f"1/{total} Bullish · Waiting for confirmation"
        elif bears == 1 and bulls == 0:
            cls, text = "tf-align-neutral", f"1/{total} Bearish · Waiting for confirmation"
        else:
            cls, text = "tf-align-neutral", f"0/{total} Aligned · Market sideways"
        return f'<span class="tf-alignment-badge {cls}">{text}</span>'

    def _render_equity_summary_chips(self, payload: dict[str, Any]) -> str:
        chart = build_equity_chart_payload(payload.get("equity_chart_rows") or [])
        rows = chart.get("rows") or []
        if not rows:
            return ""
        current_pct = float(rows[-1]["delta_pct"])
        peak_pct = float(chart["max_point"][1]) if chart.get("max_point") else current_pct
        low_pct = float(chart["min_point"][1]) if chart.get("min_point") else current_pct
        cur_cls = "value-green" if current_pct > 0 else "value-red" if current_pct < 0 else "value-muted"
        return f"""
          <div class="chart-stat-chips" aria-label="Equity summary">
            <span class="chart-stat-chip"><span>Current</span><strong class="{cur_cls}">{current_pct:+.2f}%</strong></span>
            <span class="chart-stat-chip"><span>Peak</span><strong class="value-green">{peak_pct:+.2f}%</strong></span>
            <span class="chart-stat-chip"><span>Low</span><strong class="value-red">{low_pct:+.2f}%</strong></span>
          </div>"""

    def _render_timeframe_cards(self, payload: dict[str, Any]) -> str:
        cards = payload.get("timeframe_context_cards") or []
        html_parts: list[str] = []
        for card in cards:
            signal = str(card.get("signal") or "NO_SIGNAL")
            tf_display = signal.replace("_", " ")
            pill_cls = "tf-pill-buy" if signal in {"BUY", "LONG"} else "tf-pill-sell" if signal in {"SELL", "SHORT"} else "tf-pill-neutral"
            stats_html = "".join(
                f'<div><span>{self._escape(stat.get("label", "—"))}</span>'
                f'{self._strong(stat.get("value", "—"), kind=str(stat.get("kind") or "generic"))}</div>'
                for stat in (card.get("stats") or [])[:3]
            )
            html_parts.append(
                f"""
                <article class="timeframe-card">
                  <div class="timeframe-card-head">
                    <span>{self._escape(card.get('label', '—'))}</span>
                    <span class="tf-signal-pill {pill_cls}">{self._escape(tf_display)}</span>
                  </div>
                  <p class="timeframe-role">{self._escape(card.get('role', 'Market context for this timeframe.'))}</p>
                  <div class="timeframe-stats">{stats_html}</div>
                </article>
                """
            )
        return "".join(html_parts)

    def _render_hero(self, *, profile: dict[str, Any]) -> str:
        return render_futures_runtime_hero(
            title="Bitcoin Futures Long/Short Signals & Execution",
            href="../overview_futures/index.html",
            intro="",
            subline=None,
        )

    @staticmethod
    def _render_navigation() -> str:
        return render_site_navigation(active_page="overview_futures")
        return """
      <div class="global-nav-shell">

        <nav class="global-nav" aria-label="Primary navigation">

          <a class="global-brand" href="../../../public_site/">Bitcoin Live Signals</a>

          <div class="global-nav-links"><a href="../../../public_site/">Home</a><a href="../../../spot/dashboard/overview_spot/">Spot</a><a class="active" href="../overview_futures/">Futures</a><a href="../../../futures_hedge/dashboard/overview_hedge/">Hedge</a><a href="../../../public_site/news/">News</a><a href="../../../public_site/resources/">Resources</a><a href="../../../public_site/about/">About</a></div>

        </nav>

      </div>

      <div class="subnav-shell">
        <nav class="subnav-mobile-menu" data-subnav-menu>
          <a class="subnav-link subnav-link-primary active" href="../overview_futures/">Overview</a><a class="subnav-link subnav-link-primary" href="../portfolio_futures/">Portfolio</a><a class="subnav-link subnav-link-primary" href="../trade_outcomes_futures/">Trade</a><a class="subnav-link subnav-link-primary" href="../strategy_edge_futures/">Strategy</a><a class="subnav-link subnav-link-primary" href="../orderbook_futures/">Orderbook</a>
        </nav>
        <nav class="subnav">
          <div class="subnav-row subnav-row-primary"><a class="subnav-link subnav-link-primary active" href="../overview_futures/">Overview</a><a class="subnav-link subnav-link-primary" href="../portfolio_futures/">Portfolio</a><a class="subnav-link subnav-link-primary" href="../trade_outcomes_futures/">Trade</a><a class="subnav-link subnav-link-primary" href="../strategy_edge_futures/">Strategy</a><a class="subnav-link subnav-link-primary" href="../orderbook_futures/">Orderbook</a></div>
        </nav>
      </div>
      <script>
        (() => {
          const shell = document.querySelector(".subnav-shell");
          const menu = shell?.querySelector("[data-subnav-menu]");
          if (!shell || !menu) return;
          let toggle = document.querySelector("[data-subnav-toggle]");
          if (!toggle) {
            const note = document.querySelector(".hero-note");
            if (note) {
              let row = note.closest(".hero-note-row");
              if (!row) {
                row = document.createElement("div");
                row.className = "hero-note-row";
                note.parentNode?.insertBefore(row, note);
                row.appendChild(note);
              }
              toggle = document.createElement("button");
              toggle.className = "subnav-toggle";
              toggle.type = "button";
              toggle.setAttribute("data-subnav-toggle", "");
              toggle.setAttribute("aria-expanded", "false");
              toggle.setAttribute("aria-label", "Open navigation menu");
              toggle.textContent = "☰";
              row.appendChild(toggle);
            }
          }
          if (!toggle) return;
          menu.setAttribute("aria-hidden", "true");
          const setMenuPosition = () => {
            const rect = toggle.getBoundingClientRect();
            const top = Math.round(rect.bottom);
            menu.style.top = `${top}px`;
            menu.style.maxHeight = `calc(100vh - ${top}px)`;
            menu.style.right = "16px";
            menu.style.left = "auto";
          };
          const closeMenu = () => {
            shell.classList.remove("subnav-open");
            toggle.setAttribute("aria-expanded", "false");
            menu.setAttribute("aria-hidden", "true");
          };
          toggle.addEventListener("click", (event) => {
            event.stopPropagation();
            const isOpen = shell.classList.toggle("subnav-open");
            toggle.setAttribute("aria-expanded", isOpen ? "true" : "false");
            menu.setAttribute("aria-hidden", isOpen ? "false" : "true");
            if (isOpen) setMenuPosition();
          });
          document.addEventListener("click", (event) => {
            if (!shell.classList.contains("subnav-open")) return;
            const target = event.target;
            if (!(target instanceof Element)) return;
            if (toggle.contains(target) || menu.contains(target)) return;
            closeMenu();
          });
          menu.addEventListener("click", (event) => {
            const target = event.target;
            if (!(target instanceof Element)) return;
            if (target.closest("a, button")) closeMenu();
          });
          const marketButtons = Array.from(document.querySelectorAll("[data-market-href]"));
          marketButtons.forEach((button) => {
            button.addEventListener("click", (event) => {
              event.preventDefault();
              const href = button.getAttribute("data-market-href");
              if (!href) return;
              window.location.href = href;
            });
          });
          document.addEventListener("keydown", (event) => {
            if (event.key === "Escape") closeMenu();
          });
        })();
      </script>
"""

    @staticmethod
    def _fmt(value: Any) -> str:
        try:
            return f"{float(value):.2f}"
        except (TypeError, ValueError):
            return "—"
