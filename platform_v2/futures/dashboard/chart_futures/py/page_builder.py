"""Build the dedicated Futures 5x Interactive Chart page."""

from __future__ import annotations

from pathlib import Path

from platform_v2.futures.dashboard.components import render_futures_runtime_hero
from platform_v2.shared.frontend.charts.live_candle_chart import (
    export_live_chart_data,
    render_live_candle_chart_scripts,
    render_live_candle_chart_section,
)
from platform_v2.shared.frontend.components import (
    render_page_head,
    render_runtime_clock_script,
    render_site_footer,
    render_site_navigation,
)


class ChartFuturesPageService:
    """Generate the dedicated Bitcoin Futures 5x live chart page and export its JSON data."""

    _TARGET_DIR = Path(__file__).resolve().parents[1]
    _TARGET_PATH = _TARGET_DIR / "index.html"

    def build_and_store(self) -> Path:
        self._TARGET_DIR.mkdir(parents=True, exist_ok=True)
        export_live_chart_data("futures", self._TARGET_DIR / "data")
        html_text = self._render_html()
        self._TARGET_PATH.write_text(html_text, encoding="utf-8")
        return self._TARGET_PATH

    @staticmethod
    def _render_html() -> str:
        return f"""<!DOCTYPE html>
<!-- ssh-generator: chart_futures.py.page_builder.v2026-12-27 -->
<html lang="en">
  <head>
{render_page_head(
    title="Bitcoin Futures 5x Live Chart & Positions | Bitcoin Live Signals",
    description="Interactive BTCUSDT Futures 5x candlestick chart with recorded LONG/SHORT entries, TP/SL zones, EMA indicators, drawing tools, and fullscreen view.",
    canonical_path="/futures/dashboard/chart_futures/index.html",
    css_href="./css/styles.css?v=20261228-4",
    favicon_prefix="../../../public_site/",
    extra_css_hrefs=(
        "../../../shared/frontend/charts/live_candle_chart/css/widget.css?v=20261228-4",
    ),
    og_description="Interactive BTCUSDT Futures 5x candlestick chart with recorded positions, TP/SL zones, and technical drawing tools.",
    twitter_description="Interactive BTCUSDT Futures 5x candlestick chart with recorded positions, TP/SL zones, and technical drawing tools.",
)}
  </head>
  <body>
    <main class="page chart-page-shell">
      <header class="page-chrome">
        {render_futures_runtime_hero(
            title="Bitcoin Futures 5x Interactive Chart & Positions",
            href="../chart_futures/",
            intro="",
            subline=None,
        )}
        {render_site_navigation(active_page="chart_futures")}
      </header>

      <section class="grid">
        {render_live_candle_chart_section(
            market="futures",
            table_collapsed=False,
        )}
      </section>
    </main>
    {render_site_footer()}
    {render_live_candle_chart_scripts(market="futures")}
    {render_runtime_clock_script()}
  </body>
</html>
"""
