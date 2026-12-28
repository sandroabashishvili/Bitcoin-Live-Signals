import {
  DEFAULT_MARGINS,
  calcEma,
  fmtDur,
  fmtNum,
  fmtPnl,
  fmtShortTime,
  humanReason,
  isLongSide,
  tfSeconds,
} from "./utils.js";
import { createInitialState, loadMarket, rebuildTradeMap } from "./state.js";
import { createOverlay } from "./overlay.js";
import { createPanZoom } from "./pan_zoom.js";
import { createDrawings } from "./drawings.js";
import { createTradesTable } from "./table.js";

const state = createInitialState();

const chartCard = document.getElementById("chart-card");
const container = document.getElementById("chart-container");
if (!container) {
  throw new Error("Chart container #chart-container not found");
}
const overlay = document.getElementById("overlay-canvas");
const tooltipEl = document.getElementById("hover-tooltip");
const ctxMenu = document.getElementById("chart-context-menu");
const styleBar = document.getElementById("draw-style-bar");
const dsToolName = document.getElementById("ds-tool-name");
const dsDeleteBtn = document.getElementById("ds-delete");
const ohlcEl = document.getElementById("ohlc-values");
const banner = document.getElementById("selected-trade-banner");
const clearBtn = document.getElementById("clear-lines");
const utcClock = document.getElementById("utc-clock");
const autoScaleBtn = document.getElementById("btn-auto-scale");

const isMobileViewport = () => window.matchMedia("(max-width: 720px)").matches;

const chart = LightweightCharts.createChart(container, {
  layout: {
    background: { type: "solid", color: "#0b0e11" },
    textColor: "#9aa4b2",
    fontSize: isMobileViewport() ? 11 : 13,
  },
  grid: {
    vertLines: { color: "#1c2128" },
    horzLines: { color: "#1c2128" },
  },
  crosshair: {
    mode: LightweightCharts.CrosshairMode.Normal,
    vertLine: { color: "#474d57", labelBackgroundColor: "#2b3139" },
    horzLine: { color: "#474d57", labelBackgroundColor: "#2b3139" },
  },
  rightPriceScale: {
    borderColor: "#2b3139",
    scaleMargins: { ...DEFAULT_MARGINS },
  },
  timeScale: {
    borderColor: "#2b3139",
    timeVisible: true,
    secondsVisible: false,
    rightOffset: isMobileViewport() ? 6 : 14,
  },
  handleScroll: {
    mouseWheel: true,
    pressedMouseMove: true,
    horzTouchDrag: true,
    vertTouchDrag: !isMobileViewport(),
  },
  handleScale: {
    axisPressedMouseMove: { time: true, price: true },
    mouseWheel: true,
    pinch: true,
  },
  width: container.clientWidth,
  height: container.clientHeight,
});

const candleSeries = chart.addCandlestickSeries({
  upColor: "#0ecb81",
  downColor: "#f6465d",
  borderVisible: false,
  wickUpColor: "#0ecb81",
  wickDownColor: "#f6465d",
  priceLineColor: "#7d8590",
  priceLineWidth: 1,
  priceLineStyle: LightweightCharts.LineStyle.LargeDashed,
  autoscaleInfoProvider: (original) => {
    if (state.manualPriceRange) {
      return {
        priceRange: {
          minValue: state.manualPriceRange.min,
          maxValue: state.manualPriceRange.max,
        },
      };
    }
    return original();
  },
});

const volumeSeries = chart.addHistogramSeries({
  priceFormat: { type: "volume" },
  priceScaleId: "",
});
volumeSeries.priceScale().applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });

const ema20Series = chart.addLineSeries({ color: "#38bdf8", lineWidth: 1.5, priceLineVisible: false, lastValueVisible: false });
const ema50Series = chart.addLineSeries({ color: "#f0b90b", lineWidth: 1.5, priceLineVisible: false, lastValueVisible: false });
const ema200Series = chart.addLineSeries({ color: "#c084fc", lineWidth: 1.8, priceLineVisible: false, lastValueVisible: false });

const overlayApi = createOverlay({ state, chart, candleSeries, container, overlay });
const panZoomApi = createPanZoom({
  state,
  chart,
  candleSeries,
  container,
  autoScaleBtn,
  getPriceAxisWidth: overlayApi.getPriceAxisWidth,
  redrawOverlay: overlayApi.redrawOverlay,
});

let tableApi = null;
let livePriceLines = [];

function clearLivePriceLines() {
  livePriceLines.forEach((l) => candleSeries.removePriceLine(l));
  livePriceLines = [];
}

function drawLiveOpenPriceLines() {
  clearLivePriceLines();
}

function clearTradeLines() {
  state.priceLines.forEach((l) => candleSeries.removePriceLine(l));
  state.priceLines = [];
  state.selectedTrade = null;
  candleSeries.applyOptions({ priceLineVisible: true, lastValueVisible: true });
  clearBtn.style.display = "none";
  banner.innerHTML = "";
  document.querySelectorAll("#trades-tbody tr.selected").forEach((r) => r.classList.remove("selected"));
  drawLiveOpenPriceLines();
  overlayApi.redrawOverlay();
}

function selectTrade(tr, zoomToTrade = true) {
  if (!tr) return;
  if (!zoomToTrade && state.selectedTrade && state.selectedTrade.id === tr.id) {
    clearTradeLines();
    return;
  }
  clearTradeLines();
  clearLivePriceLines();
  state.selectedTrade = tr;
  candleSeries.applyOptions({ priceLineVisible: false, lastValueVisible: false });
  clearBtn.style.display = "inline-block";

  const row = tableApi?.tbody.querySelector(`tr[data-id="${CSS.escape(tr.id)}"]`);
  if (row) row.classList.add("selected");

  if (tr.entry) {
    state.priceLines.push(candleSeries.createPriceLine({ price: tr.entry, color: "#f0b90b", lineWidth: 1, lineStyle: 0, title: "" }));
  }
  if (tr.tp) {
    state.priceLines.push(candleSeries.createPriceLine({ price: tr.tp, color: "#0ecb81", lineWidth: 1, lineStyle: 2, title: "" }));
  }
  if (tr.sl) {
    state.priceLines.push(candleSeries.createPriceLine({ price: tr.sl, color: "#f6465d", lineWidth: 1, lineStyle: 2, title: "" }));
  }
  if (tr.lock) {
    state.priceLines.push(candleSeries.createPriceLine({ price: tr.lock, color: "#38bdf8", lineWidth: 1, lineStyle: 2, title: "" }));
  }

  if (zoomToTrade) {
    const isOpen = tr.status === "OPEN" || !tr.close_time;
    if (isOpen && state.currentCandles.length) {
      const lastIdx = state.currentCandles.length - 1;
      chart.timeScale().setVisibleLogicalRange({
        from: Math.max(0, lastIdx - 34),
        to: lastIdx + 18,
      });
    } else {
      const bucket = tfSeconds(state.tf);
      const dur = Math.max(bucket * 4, (tr.close_time || tr.open_time) - tr.open_time);
      const pad = Math.max(bucket * 18, Math.round(dur * 1.4));
      chart.timeScale().setVisibleRange({
        from: tr.open_time - pad,
        to: (tr.close_time || tr.open_time) + pad,
      });
    }

    const prices = [tr.entry, tr.tp, tr.sl, tr.exit].filter((v) => v != null && !Number.isNaN(v));
    if (prices.length >= 2) {
      const pMin = Math.min(...prices);
      const pMax = Math.max(...prices);
      const pSpan = Math.max(pMax - pMin, tr.entry * 0.008);
      panZoomApi.applyManualPriceRange({ min: pMin - pSpan * 0.45, max: pMax + pSpan * 0.45 });
    } else {
      panZoomApi.setAutoScale(true);
    }
  }

  const pnlCls = tr.pnl >= 0 ? "up" : "down";
  const lockPart = tr.lock ? ` · LOCK <strong style="color:#38bdf8">$${fmtNum(tr.lock)}</strong>` : "";
  banner.innerHTML = `
    <strong>#${tr.seq} ${tr.side}</strong> ·
    Entry <strong>$${fmtNum(tr.entry)}</strong> ·
    TP <strong class="up">${tr.tp ? "$" + fmtNum(tr.tp) : "—"}</strong> ·
    SL <strong class="down">${tr.sl ? "$" + fmtNum(tr.sl) : "—"}</strong>${lockPart} ·
    <strong class="${pnlCls}">${fmtPnl(tr.pnl)}</strong>
    <button class="banner-close-x" id="banner-clear-x" title="Clear highlighted position">✕</button>
  `;
  document.getElementById("banner-clear-x")?.addEventListener("click", clearTradeLines);
  requestAnimationFrame(overlayApi.redrawOverlay);
}

const drawingsApi = createDrawings({
  state,
  chart,
  container,
  overlay,
  ctxMenu,
  styleBar,
  dsToolName,
  dsDeleteBtn,
  tooltipEl,
  overlayApi,
  panZoomApi,
  clearTradeLines,
});

tableApi = createTradesTable({ state, selectTrade });

function updateLegend(bar) {
  if (!bar) return;
  const diff = bar.close - bar.open;
  const pct = bar.open ? (diff / bar.open) * 100 : 0;
  const cls = diff >= 0 ? "up" : "down";
  ohlcEl.innerHTML = `
    <span>BTCUSDT · ${state.market.toUpperCase()} · ${state.tf}</span>
    <span>O<strong class="${cls}">${fmtNum(bar.open)}</strong></span>
    <span>H<strong class="${cls}">${fmtNum(bar.high)}</strong></span>
    <span>L<strong class="${cls}">${fmtNum(bar.low)}</strong></span>
    <span>C<strong class="${cls}">${fmtNum(bar.close)}</strong></span>
    <span class="${cls}"><strong>${diff >= 0 ? "+" : ""}${fmtNum(diff)} (${pct >= 0 ? "+" : ""}${pct.toFixed(2)}%)</strong></span>
    <span>Vol<strong>${fmtNum(bar.vol)}</strong></span>
  `;
}

function renderTooltip(time, point, directItem = null) {
  if (state.tool !== "cursor") {
    tooltipEl.style.display = "none";
    return;
  }
  const tradesHere = directItem
    ? [directItem]
    : (state.showTrades ? state.tradeMapByTime.get(time) || [] : []);
  if (!tradesHere.length) {
    tooltipEl.style.display = "none";
    if (state.hoveredTrade) {
      state.hoveredTrade = null;
      overlayApi.redrawOverlay();
    }
    return;
  }

  const item = tradesHere[0];
  const tr = item.trade;
  if (!state.hoveredTrade || state.hoveredTrade.id !== tr.id) {
    state.hoveredTrade = tr;
    overlayApi.redrawOverlay();
  }

  const isLong = isLongSide(tr.side);
  const rInfo = humanReason(tr.exit_reason, tr.status);
  const pnlCls = tr.pnl >= 0 ? "up" : "down";
  const extraCount = tradesHere.length > 1 ? ` (+${tradesHere.length - 1})` : "";
  tooltipEl.innerHTML = `
    <div class="tt-head">
      <span class="pill ${isLong ? "pill-long" : "pill-short"}">#${tr.seq} ${tr.side} · ${item.kind}${extraCount}</span>
      <span class="${pnlCls}">${fmtPnl(tr.pnl)}</span>
    </div>
    <div class="tt-grid">
      <span>Opened</span><strong>${fmtShortTime(tr.open_time)}</strong>
      <span>Closed</span><strong>${fmtShortTime(tr.close_time)} (${fmtDur(tr.open_time, tr.close_time)})</strong>
      <span>Entry</span><strong>$${fmtNum(tr.entry)}</strong>
      <span>Take Profit</span><strong class="up">${tr.tp ? "$" + fmtNum(tr.tp) : "—"}</strong>
      <span>Stop Loss</span><strong class="down">${tr.sl ? "$" + fmtNum(tr.sl) : "—"}</strong>
      <span>Exit</span><strong>${tr.exit ? "$" + fmtNum(tr.exit) : "—"}</strong>
      <span>Outcome</span><strong>${rInfo.label}</strong>
    </div>
    <div class="tt-hint">Click candle to pin #${tr.seq} Entry / TP / SL zone</div>
  `;

  tooltipEl.style.display = "block";
  const margin = 16;
  const tw = tooltipEl.offsetWidth || 260;
  const th = tooltipEl.offsetHeight || 180;
  let left = point.x + margin;
  if (left + tw > container.clientWidth - 70) left = point.x - tw - margin;
  const top = Math.max(10, Math.min(container.clientHeight - th - 10, point.y - th / 2));
  tooltipEl.style.left = `${Math.max(8, left)}px`;
  tooltipEl.style.top = `${top}px`;
}

function applyChartFilters() {
  state.page = 1;
  rebuildTradeMap(state);
  tableApi.renderTable();
  overlayApi.redrawOverlay();
}

async function render(forceReload = false) {
  clearTradeLines();
  tooltipEl.style.display = "none";
  const { candles, trades } = await loadMarket(state, state.market, forceReload);
  const raw = candles[state.tf] || [];
  const candleSet = new Set();
  const cData = raw.map(([t, o, h, l, c, v]) => {
    candleSet.add(t);
    return { time: t, open: o, high: h, low: l, close: c, vol: v };
  });

  state.currentCandles = cData;
  state.candleSet = candleSet;
  state.allTrades = trades;

  const vData = cData.map((b) => ({
    time: b.time,
    value: b.vol,
    color: b.close >= b.open ? "rgba(14, 203, 129, 0.35)" : "rgba(246, 70, 93, 0.35)",
  }));

  candleSeries.setData(cData);
  candleSeries.setMarkers([]);
  volumeSeries.setData(state.showVolume ? vData : []);
  ema20Series.setData(state.ema20 ? calcEma(cData, 20) : []);
  ema50Series.setData(state.ema50 ? calcEma(cData, 50) : []);
  ema200Series.setData(state.ema200 ? calcEma(cData, 200) : []);
  if (cData.length) updateLegend(cData[cData.length - 1]);

  panZoomApi.setAutoScale(true);
  rebuildTradeMap(state);
  drawLiveOpenPriceLines();
  panZoomApi.applyViewRange();
  state.page = 1;
  tableApi.renderTable();
}

// Chart subscriptions
chart.subscribeCrosshairMove((param) => {
  if (!param || !param.point) {
    tooltipEl.style.display = "none";
    if (state.hoveredTrade) {
      state.hoveredTrade = null;
      overlayApi.redrawOverlay();
    }
    return;
  }
  if (state.tool === "cursor") {
    const drawHit = drawingsApi.hitTestDrawing(param.point.x, param.point.y);
    const badgeHit = overlayApi.hitTestBadge(param.point.x, param.point.y);
    container.style.cursor = drawHit >= 0 || badgeHit ? "pointer" : "grab";
    if (badgeHit) {
      if (!state.hoveredTrade || state.hoveredTrade.id !== badgeHit.trade.id) {
        state.hoveredTrade = badgeHit.trade;
        overlayApi.redrawOverlay();
      }
      renderTooltip(badgeHit.trade.open_time, param.point, badgeHit);
      return;
    }
  }
  if (!param.time) {
    tooltipEl.style.display = "none";
    if (state.hoveredTrade) {
      state.hoveredTrade = null;
      overlayApi.redrawOverlay();
    }
    return;
  }
  const bar = state.currentCandles.find((b) => b.time === param.time);
  if (bar) updateLegend(bar);
  renderTooltip(param.time, param.point);
});

let badgeTapStart = null;
let lastDirectTapTs = 0;

container.addEventListener("pointerdown", (e) => {
  if (state.tool !== "cursor") return;
  if (e.pointerType === "mouse" && e.button !== 0) return;
  const rect = container.getBoundingClientRect();
  badgeTapStart = {
    x: e.clientX - rect.left,
    y: e.clientY - rect.top,
    pointerType: e.pointerType,
    time: performance.now(),
  };
}, { capture: true });

container.addEventListener("pointerup", (e) => {
  if (!badgeTapStart || state.tool !== "cursor") {
    badgeTapStart = null;
    return;
  }
  const start = badgeTapStart;
  badgeTapStart = null;
  const rect = container.getBoundingClientRect();
  const x = e.clientX - rect.left;
  const y = e.clientY - rect.top;
  const moved = Math.hypot(x - start.x, y - start.y);
  const elapsed = performance.now() - start.time;
  if (moved > 10 || elapsed > 500) return;
  if (x >= rect.width - overlayApi.getPriceAxisWidth() || y >= rect.height - 28) return;

  const pad = start.pointerType === "touch" ? 12 : 6;
  const badgeHit = overlayApi.hitTestBadge(x, y, pad);
  if (badgeHit) {
    lastDirectTapTs = performance.now();
    tooltipEl.style.display = "none";
    selectTrade(badgeHit.trade, false);
    return;
  }
  if (start.pointerType === "touch" && state.selectedTrade) {
    const drawHit = drawingsApi.hitTestDrawing(x, y);
    if (drawHit < 0) {
      lastDirectTapTs = performance.now();
      clearTradeLines();
    }
  }
}, { capture: true });

chart.subscribeClick((param) => {
  drawingsApi.hideContextMenu();
  if (state.tool !== "cursor") return;
  if (performance.now() - lastDirectTapTs < 350) return;
  if (param && param.point) {
    const drawHit = drawingsApi.hitTestDrawing(param.point.x, param.point.y);
    if (drawHit >= 0) {
      drawingsApi.selectDrawing(drawHit);
      return;
    }
    if (state.selectedDrawingIdx >= 0) drawingsApi.selectDrawing(-1);

    const badgeHit = overlayApi.hitTestBadge(param.point.x, param.point.y, 6);
    if (badgeHit) {
      selectTrade(badgeHit.trade, false);
      return;
    }
  }
  if (!param || !param.time) {
    if (state.selectedTrade) clearTradeLines();
    return;
  }
  const tradesHere = state.tradeMapByTime.get(param.time);
  if (tradesHere && tradesHere.length) selectTrade(tradesHere[0].trade, false);
  else if (state.selectedTrade) clearTradeLines();
});

chart.timeScale().subscribeVisibleTimeRangeChange(() => requestAnimationFrame(overlayApi.redrawOverlay));
container.addEventListener("pointermove", (e) => {
  if (e.buttons) requestAnimationFrame(overlayApi.redrawOverlay);
});

// Topbar & Footer Controls
document.querySelectorAll("#market-group .btn").forEach((b) => {
  b.addEventListener("click", () => {
    document.querySelectorAll("#market-group .btn").forEach((x) => x.classList.remove("active"));
    b.classList.add("active");
    state.market = b.dataset.market;
    render();
  });
});

document.querySelectorAll("#tf-group .btn").forEach((b) => {
  b.addEventListener("click", () => {
    document.querySelectorAll("#tf-group .btn").forEach((x) => x.classList.remove("active"));
    b.classList.add("active");
    state.tf = b.dataset.tf;
    render();
  });
});

document.querySelectorAll("#range-group .btn").forEach((b) => {
  b.addEventListener("click", () => {
    document.querySelectorAll("#range-group .btn").forEach((x) => x.classList.remove("active"));
    b.classList.add("active");
    state.days = Number(b.dataset.days);
    panZoomApi.applyViewRange();
  });
});

document.querySelectorAll("#scale-group .btn[data-scale]").forEach((b) => {
  b.addEventListener("click", () => {
    const target = b.dataset.scale;
    const alreadyActive = state.scaleMode === target;
    document.querySelectorAll("#scale-group .btn[data-scale]").forEach((x) => x.classList.remove("active"));
    if (alreadyActive) {
      state.scaleMode = "normal";
    } else {
      b.classList.add("active");
      state.scaleMode = target;
    }
    const modeMap = {
      normal: LightweightCharts.PriceScaleMode.Normal,
      log: LightweightCharts.PriceScaleMode.Logarithmic,
      pct: LightweightCharts.PriceScaleMode.Percentage,
    };
    chart.priceScale("right").applyOptions({ mode: modeMap[state.scaleMode] });
    requestAnimationFrame(overlayApi.redrawOverlay);
  });
});

autoScaleBtn.addEventListener("click", () => panZoomApi.setAutoScale(!state.autoScale));

document.querySelectorAll("#chart-filter-side .btn").forEach((b) => {
  b.addEventListener("click", () => {
    document.querySelectorAll("#chart-filter-side .btn").forEach((x) => x.classList.remove("active"));
    b.classList.add("active");
    state.filterSide = b.dataset.side;
    applyChartFilters();
  });
});

document.querySelectorAll("#chart-filter-outcome .btn").forEach((b) => {
  b.addEventListener("click", () => {
    document.querySelectorAll("#chart-filter-outcome .btn").forEach((x) => x.classList.remove("active"));
    b.classList.add("active");
    state.filterOutcome = b.dataset.outcome;
    applyChartFilters();
  });
});

const bindToggle = (id, key, label, onClass = "toggle-on", mode = "render") => {
  const btn = document.getElementById(id);
  btn.addEventListener("click", () => {
    state[key] = !state[key];
    btn.classList.toggle(onClass, state[key]);
    btn.textContent = (state[key] ? "✓ " : "") + label;
    if (mode === "render") render();
    else overlayApi.redrawOverlay();
  });
};
bindToggle("toggle-trades", "showTrades", "Positions", "toggle-on", "overlay");
bindToggle("toggle-links", "showLinks", "Links", "toggle-on", "overlay");
bindToggle("toggle-volume", "showVolume", "Vol", "toggle-on", "render");
bindToggle("toggle-ema20", "ema20", "EMA 20", "ema-20-on", "render");
bindToggle("toggle-ema50", "ema50", "EMA 50", "ema-50-on", "render");
bindToggle("toggle-ema200", "ema200", "EMA 200", "ema-200-on", "render");

clearBtn.addEventListener("click", clearTradeLines);
document.getElementById("btn-refresh").addEventListener("click", () => render(true));

document.getElementById("btn-shot").addEventListener("click", () => {
  const base = chart.takeScreenshot();
  const merged = document.createElement("canvas");
  merged.width = base.width;
  merged.height = base.height;
  const mctx = merged.getContext("2d");
  mctx.drawImage(base, 0, 0);
  mctx.drawImage(overlay, 0, 0, base.width, base.height);
  const a = document.createElement("a");
  a.href = merged.toDataURL("image/png");
  a.download = `btcusdt_${state.market}_${state.tf}.png`;
  a.click();
});

const fsBtn = document.getElementById("btn-fs");
const setPseudoFullscreen = (active) => {
  chartCard.classList.toggle("is-fullscreen", active);
  document.body.classList.toggle("ssh-chart-fs-lock", active);
  fsBtn.textContent = active ? "✕" : "⛶";
  fsBtn.title = active ? "Exit Fullscreen" : "Toggle Fullscreen";
  setTimeout(resize, 60);
  setTimeout(resize, 220);
};

fsBtn.addEventListener("click", () => {
  const inNativeFs = Boolean(document.fullscreenElement);
  const inPseudoFs = chartCard.classList.contains("is-fullscreen");
  if (inNativeFs) {
    document.exitFullscreen?.();
    return;
  }
  if (inPseudoFs) {
    setPseudoFullscreen(false);
    return;
  }
  // On narrow mobile viewports (and iOS Safari), CSS fixed 100dvh fullscreen
  // is far more reliable than native requestFullscreen().
  if (isMobileViewport() || !chartCard.requestFullscreen) {
    setPseudoFullscreen(true);
    return;
  }
  chartCard.requestFullscreen().catch(() => setPseudoFullscreen(true));
});

document.addEventListener("fullscreenchange", () => {
  const active = Boolean(document.fullscreenElement);
  fsBtn.textContent = active ? "✕" : "⛶";
  setTimeout(resize, 80);
  setTimeout(resize, 220);
});

window.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && chartCard.classList.contains("is-fullscreen")) {
    setPseudoFullscreen(false);
  }
});

const mobileDrawBtn = document.getElementById("btn-mobile-draw");
mobileDrawBtn?.addEventListener("click", () => {
  const open = chartCard.classList.toggle("draw-rail-open");
  mobileDrawBtn.classList.toggle("active", open);
  setTimeout(resize, 30);
});

const tickClock = () => { utcClock.textContent = new Date().toISOString().slice(11, 19) + " UTC"; };
tickClock();
setInterval(tickClock, 1000);

const resize = () => {
  const mobile = isMobileViewport();
  chart.applyOptions({
    width: container.clientWidth,
    height: container.clientHeight,
    layout: { fontSize: mobile ? 11 : 13 },
    timeScale: { rightOffset: mobile ? 6 : 14 },
    handleScroll: { vertTouchDrag: !mobile },
  });
  requestAnimationFrame(overlayApi.redrawOverlay);
};
window.addEventListener("resize", resize);
window.addEventListener("orientationchange", () => setTimeout(resize, 200));

// Silent background auto-refresh:
// Waits for the 15m cycle window (:01:30, :16:30, :31:30, :46:30 UTC), then uses
// tiny HTTP HEAD checks (~200 bytes) every 30s (up to 4 min) until the server's
// Last-Modified/ETag actually changes — only then downloads the updated JSON.
let lastCycleBucket = Math.floor((Date.now() - 90_000) / (15 * 60_000));
let lastServerStamp = "";
let autoRefreshBusy = false;

function currentCycleBucket() {
  return Math.floor((Date.now() - 90_000) / (15 * 60_000));
}

function msUntilNextCycleWindow() {
  const now = new Date();
  const minute = now.getUTCMinutes();
  const second = now.getUTCSeconds();
  // Start checking at :01:30, :16:30, :31:30, :46:30 UTC
  const targets = [1, 16, 31, 46];
  const nextMin = targets.find((m) => m > minute || (m === minute && second < 30));
  const deltaMin = nextMin !== undefined ? nextMin - minute : (60 - minute) + 1;
  const deltaSec = deltaMin * 60 - second + 30;
  return Math.max(10_000, deltaSec * 1000);
}

async function fetchServerStamp() {
  try {
    const base = state.dataBase || "./data";
    const res = await fetch(`${base}/events_${state.market}.json?t=${Date.now()}`, {
      method: "HEAD",
      cache: "no-store",
    });
    if (!res.ok) return "";
    return `${res.headers.get("etag") || ""}|${res.headers.get("last-modified") || ""}|${res.headers.get("content-length") || ""}`;
  } catch {
    return "";
  }
}

function dataFingerprint(cData, trades) {
  const lastBar = cData.length ? cData[cData.length - 1] : null;
  const lastTr = trades.length ? trades[trades.length - 1] : null;
  return [
    cData.length,
    lastBar ? `${lastBar.time}:${lastBar.close}` : "",
    trades.length,
    lastTr ? `${lastTr.id}:${lastTr.status}:${lastTr.exit_reason || ""}:${lastTr.pnl ?? ""}` : "",
  ].join("|");
}

async function silentAutoRefresh() {
  if (autoRefreshBusy || document.visibilityState !== "visible") return false;
  autoRefreshBusy = true;
  try {
    const stamp = await fetchServerStamp();
    if (stamp && lastServerStamp && stamp === lastServerStamp) {
      return false;
    }

    const prevFp = dataFingerprint(state.currentCandles, state.allTrades);
    const { candles, trades } = await loadMarket(state, state.market, true);
    if (stamp) lastServerStamp = stamp;
    lastCycleBucket = currentCycleBucket();

    const raw = candles[state.tf] || [];
    const candleSet = new Set();
    const cData = raw.map(([t, o, h, l, c, v]) => {
      candleSet.add(t);
      return { time: t, open: o, high: h, low: l, close: c, vol: v };
    });
    const nextFp = dataFingerprint(cData, trades);
    if (nextFp === prevFp) return false;

    const savedRange = chart.timeScale().getVisibleLogicalRange();
    const selectedId = state.selectedTrade ? state.selectedTrade.id : null;
    const candleDelta = cData.length - state.currentCandles.length;

    state.currentCandles = cData;
    state.candleSet = candleSet;
    state.allTrades = trades;

    const vData = cData.map((b) => ({
      time: b.time,
      value: b.vol,
      color: b.close >= b.open ? "rgba(14, 203, 129, 0.35)" : "rgba(246, 70, 93, 0.35)",
    }));

    candleSeries.setData(cData);
    volumeSeries.setData(state.showVolume ? vData : []);
    ema20Series.setData(state.ema20 ? calcEma(cData, 20) : []);
    ema50Series.setData(state.ema50 ? calcEma(cData, 50) : []);
    ema200Series.setData(state.ema200 ? calcEma(cData, 200) : []);
    if (cData.length) updateLegend(cData[cData.length - 1]);

    rebuildTradeMap(state);
    tableApi.renderTable();

    if (selectedId) {
      const freshTr = trades.find((t) => t.id === selectedId);
      if (freshTr) {
        selectTrade(freshTr, false);
      } else {
        clearTradeLines();
      }
    }

    if (savedRange) {
      chart.timeScale().setVisibleLogicalRange({
        from: savedRange.from + Math.max(0, candleDelta),
        to: savedRange.to + Math.max(0, candleDelta),
      });
    }
    requestAnimationFrame(overlayApi.redrawOverlay);
    return true;
  } catch {
    return false;
  } finally {
    autoRefreshBusy = false;
  }
}

async function pollUntilUpdated(retriesLeft = 8) {
  const updated = await silentAutoRefresh();
  if (updated || retriesLeft <= 1) {
    scheduleNextCycleRefresh();
    return;
  }
  setTimeout(() => pollUntilUpdated(retriesLeft - 1), 30_000);
}

function scheduleNextCycleRefresh() {
  setTimeout(() => pollUntilUpdated(8), msUntilNextCycleWindow());
}

fetchServerStamp().then((s) => { if (s) lastServerStamp = s; });
scheduleNextCycleRefresh();
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible" && currentCycleBucket() > lastCycleBucket) {
    pollUntilUpdated(4);
  }
});

render();
