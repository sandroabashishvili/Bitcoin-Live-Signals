"""Section render helpers for the Overview page."""

from __future__ import annotations

from typing import Any

from platform_v2.spot.dashboard.explanation_system import render_explanation_anchor
from platform_v2.shared.frontend.components import render_runtime_hero, render_site_navigation
from platform_v2.shared.frontend.components import render_site_footer as render_shared_site_footer


def render_panel_intro(text: str) -> str:
    import html

    return f'<p class="panel-intro">{html.escape(text)}</p>'


def render_panel_note(html_text: str) -> str:
    return f'<p class="panel-note">{html_text}</p>'


def render_panel_heading(title: str, *, explanation_key: str | None = None) -> str:
    if not explanation_key:
        return f"<h2>{title}</h2>"
    trigger = render_explanation_anchor(
        key=explanation_key,
        label_html="",
    )
    return f'<h2 class="panel-title-with-action"><span>{title}</span>{trigger}</h2>'


def render_hero(*, status_line: str) -> str:
    return render_runtime_hero(
        title="Bitcoin Spot Live Trading Signals Dashboard",
        href="../overview_spot/index.html",
        intro="",
        subline=None,
    )


def render_navigation() -> str:
    return render_site_navigation(active_page="overview_spot")


def render_footer_status(*, status_line: str) -> str:
    return ""


def render_site_footer() -> str:
    return render_shared_site_footer()


def render_timeframe_stats(renderer: Any, *, card: dict[str, Any]) -> str:
    return "".join(
        f'<div><span>{renderer.escape(stat.get("label", "—"))}</span>'
        f'{renderer.strong(stat.get("value", "—"), kind=str(stat.get("kind") or "generic"))}</div>'
        for stat in (card.get("stats") or [])[:3]
    )


def render_timeframe_cards(renderer: Any, payload: dict[str, Any]) -> str:
    cards: list[str] = []
    for card in payload.get("timeframe_context_cards") or []:
        if card.get("signal") == "NO DATA":
            cards.append(
                '<article class="timeframe-card"><span>Missing</span><h3 class="value-muted">NO DATA</h3><div class="timeframe-stats"><div>No indicator snapshot available.</div></div></article>'
            )
            continue
        timeframe_label = str(card.get("label") or "—")
        tf_signal = str(card.get("signal") or "NO_SIGNAL")
        tf_display = tf_signal.replace("_", " ")
        pill_cls = "tf-pill-buy" if tf_signal in {"BUY", "LONG"} else "tf-pill-sell" if tf_signal in {"SELL", "SHORT"} else "tf-pill-neutral"
        stats_html = render_timeframe_stats(renderer, card=card)
        cards.append(
            f"""
                <article class="timeframe-card">
                  <div class="timeframe-card-head">
                    <span>{renderer.escape(timeframe_label)}</span>
                    <span class="tf-signal-pill {pill_cls}">{renderer.escape(tf_display)}</span>
                  </div>
                  <p class="timeframe-role">{renderer.escape(card.get('role') or 'Market context for this timeframe.')}</p>
                  <div class="timeframe-stats">{stats_html}</div>
                </article>
                """
        )
    return "".join(cards)


def _render_equity_summary_chips(payload: dict[str, Any]) -> str:
    from platform_v2.shared.backend.chart_payloads import build_equity_chart_payload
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


def _render_timeframe_alignment_badge(payload: dict[str, Any]) -> str:
    cards = payload.get("timeframe_context_cards") or []
    bulls = sum(1 for c in cards if str(c.get("signal") or "").upper() in {"BUY", "LONG"})
    bears = sum(1 for c in cards if str(c.get("signal") or "").upper() in {"SELL", "SHORT"})
    total = len(cards) or 3
    if bulls > bears and bulls >= 2:
        cls, text = "tf-align-bull", f"{bulls}/{total} Bullish · Momentum building"
    elif bulls == 1 and bears == 0:
        cls, text = "tf-align-neutral", f"1/{total} Bullish · Waiting for confirmation"
    elif bears > bulls:
        cls, text = "tf-align-bear", f"{bears}/{total} Bearish · Caution on longs"
    else:
        cls, text = "tf-align-neutral", f"0/{total} Aligned · Market sideways"
    return f'<span class="tf-alignment-badge {cls}">{text}</span>'


def render_main_grid(
    renderer: Any,
    payload: dict[str, Any],
    *,
    mtf_direction: str,
) -> str:
    return f"""
      <section class="grid">
        <article class="panel overview-primary-panel">
          <div class="panel-head">
            {render_panel_heading("Live Signal", explanation_key="overview.primary_signal.panel")}
          </div>
          {renderer.render_primary_signal(payload)}
        </article>

        <article class="panel overview-context-panel">
          <div class="panel-head chart-head-with-stats">
            {render_panel_heading("Timeframe Context", explanation_key="overview.signal_context.panel")}
            {_render_timeframe_alignment_badge(payload)}
          </div>
          {render_panel_intro("Fast, primary, and higher-timeframe context in one view.")}
          <div class="timeframe-grid overview-timeframe-grid">
            {render_timeframe_cards(renderer, payload)}
          </div>
        </article>

        <article class="panel overview-compact-chart-panel chart-panel">
          <div class="panel-head chart-head-with-stats">
            {render_panel_heading("Equity Δ% from Start", explanation_key="overview.equity_chart.panel")}
            {_render_equity_summary_chips(payload)}
          </div>
          {render_panel_intro("Equity drift from starting capital across recorded daily metric snapshots.")}
          <div class="chart-shell">
            <div id="overview-equity-chart" class="chart-canvas" role="img" aria-label="Equity delta chart"></div>
          </div>
        </article>
      </section>
"""
