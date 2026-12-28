import { DEFAULT_MARGINS, tfSeconds } from "./utils.js";

export function createPanZoom({ state, chart, candleSeries, container, autoScaleBtn, getPriceAxisWidth, redrawOverlay }) {
  function captureCurrentPriceRange() {
    const plotH = Math.max(50, container.clientHeight - 28);
    const pTop = candleSeries.coordinateToPrice(0);
    const pBot = candleSeries.coordinateToPrice(plotH);
    if (pTop != null && pBot != null && pTop !== pBot) {
      return { min: Math.min(pTop, pBot), max: Math.max(pTop, pBot) };
    }
    return null;
  }

  function applyManualPriceRange(range) {
    state.manualPriceRange = range;
    state.autoScale = false;
    autoScaleBtn.classList.remove("active");
    chart.priceScale("right").applyOptions({
      autoScale: true,
      scaleMargins: { top: 0, bottom: 0 },
    });
    requestAnimationFrame(redrawOverlay);
  }

  function setAutoScale(enabled) {
    state.autoScale = enabled;
    autoScaleBtn.classList.toggle("active", enabled);
    if (enabled) {
      state.manualPriceRange = null;
      chart.priceScale("right").applyOptions({
        autoScale: true,
        scaleMargins: { ...DEFAULT_MARGINS },
      });
    } else {
      const r = captureCurrentPriceRange();
      if (r) applyManualPriceRange(r);
    }
    requestAnimationFrame(redrawOverlay);
  }

  function applyViewRange() {
    if (!state.currentCandles.length) return;
    if (state.days <= 0) {
      chart.timeScale().fitContent();
      requestAnimationFrame(redrawOverlay);
      return;
    }
    const bucket = tfSeconds(state.tf);
    const span = Math.max(state.days * 86400, bucket * 30);
    const to = state.currentCandles[state.currentCandles.length - 1].time + bucket * 4;
    const from = Math.max(state.currentCandles[0].time, to - span);
    chart.timeScale().setVisibleRange({ from, to });
    requestAnimationFrame(redrawOverlay);
  }

  // Unlimited Vertical Zoom with Mouse Wheel on the Right Price Axis
  container.addEventListener("wheel", (e) => {
    const rect = container.getBoundingClientRect();
    const relX = e.clientX - rect.left;
    if (relX >= rect.width - (getPriceAxisWidth() + 6)) {
      e.preventDefault();
      e.stopPropagation();
      const base = state.manualPriceRange || captureCurrentPriceRange();
      if (!base) return;
      const span = Math.max(1, base.max - base.min);
      const mid = (base.max + base.min) / 2;
      const factor = e.deltaY > 0 ? 1.15 : 0.87;
      const newSpan = Math.max(10, Math.min(250000, span * factor));
      applyManualPriceRange({ min: mid - newSpan / 2, max: mid + newSpan / 2 });
      return;
    }
    requestAnimationFrame(redrawOverlay);
  }, { capture: true, passive: false });

  let dragTrack = null;
  let lastAxisTapTs = 0;

  // Touch drag on the right price axis: vertical finger drag zooms price scale
  // smoothly on iOS/Android while leaving vertical page scroll free over candles.
  container.addEventListener("touchstart", (e) => {
    if (state.tool !== "cursor" || e.touches.length !== 1) return;
    const t = e.touches[0];
    const rect = container.getBoundingClientRect();
    const relX = t.clientX - rect.left;
    const relY = t.clientY - rect.top;
    if (relY >= rect.height - 28) return;
    const onPriceAxis = relX >= rect.width - (getPriceAxisWidth() + 14);
    if (!onPriceAxis) return;

    const now = performance.now();
    if (now - lastAxisTapTs < 320) {
      lastAxisTapTs = 0;
      dragTrack = null;
      setAutoScale(true);
      e.preventDefault();
      return;
    }
    lastAxisTapTs = now;

    const base = state.manualPriceRange || captureCurrentPriceRange();
    if (base) {
      dragTrack = { mode: "axis-touch", startY: t.clientY, startRange: { ...base } };
      e.stopPropagation();
    }
  }, { capture: true, passive: false });

  container.addEventListener("touchmove", (e) => {
    if (!dragTrack || dragTrack.mode !== "axis-touch" || e.touches.length !== 1) return;
    e.preventDefault();
    e.stopPropagation();
    const dyPx = e.touches[0].clientY - dragTrack.startY;
    const factor = Math.exp(dyPx * 0.008);
    const span = dragTrack.startRange.max - dragTrack.startRange.min;
    const mid = (dragTrack.startRange.max + dragTrack.startRange.min) / 2;
    const newSpan = Math.max(10, Math.min(250000, span * factor));
    applyManualPriceRange({ min: mid - newSpan / 2, max: mid + newSpan / 2 });
  }, { capture: true, passive: false });

  window.addEventListener("touchend", () => {
    if (dragTrack && dragTrack.mode === "axis-touch") dragTrack = null;
  });
  window.addEventListener("touchcancel", () => {
    if (dragTrack && dragTrack.mode === "axis-touch") dragTrack = null;
  });

  container.addEventListener("pointerdown", (e) => {
    if (e.pointerType === "touch") return;
    if (state.tool !== "cursor" || e.button !== 0) return;
    const rect = container.getBoundingClientRect();
    const relX = e.clientX - rect.left;
    const relY = e.clientY - rect.top;
    if (relY >= rect.height - 28) return;
    const onPriceAxis = relX >= rect.width - (getPriceAxisWidth() + 8);
    if (onPriceAxis) {
      e.stopPropagation();
      const base = state.manualPriceRange || captureCurrentPriceRange();
      if (base) dragTrack = { mode: "axis", startY: e.clientY, startRange: { ...base } };
      return;
    }
    const base = state.manualPriceRange || captureCurrentPriceRange();
    if (base) {
      dragTrack = {
        mode: "pan",
        startX: e.clientX,
        startY: e.clientY,
        startRange: { ...base },
        unlocked: !state.autoScale,
      };
    }
  }, { capture: true });

  window.addEventListener("pointermove", (e) => {
    if (!dragTrack) return;
    const plotH = Math.max(100, container.clientHeight - 28);
    const dyPx = e.clientY - dragTrack.startY;

    if (dragTrack.mode === "axis") {
      const factor = Math.exp(dyPx * 0.008);
      const span = dragTrack.startRange.max - dragTrack.startRange.min;
      const mid = (dragTrack.startRange.max + dragTrack.startRange.min) / 2;
      const newSpan = Math.max(10, Math.min(250000, span * factor));
      applyManualPriceRange({ min: mid - newSpan / 2, max: mid + newSpan / 2 });
      return;
    }

    const dxPx = Math.abs(e.clientX - dragTrack.startX);
    if (!dragTrack.unlocked) {
      if (Math.abs(dyPx) > 12 && Math.abs(dyPx) > dxPx * 1.1) {
        dragTrack.unlocked = true;
      } else {
        requestAnimationFrame(redrawOverlay);
        return;
      }
    }

    const span = dragTrack.startRange.max - dragTrack.startRange.min;
    const priceDelta = (dyPx / plotH) * span;
    applyManualPriceRange({
      min: dragTrack.startRange.min + priceDelta,
      max: dragTrack.startRange.max + priceDelta,
    });
  });

  window.addEventListener("pointerup", () => { dragTrack = null; });

  container.addEventListener("dblclick", (e) => {
    const rect = container.getBoundingClientRect();
    if (e.clientX - rect.left >= rect.width - (getPriceAxisWidth() + 8)) {
      setAutoScale(true);
    }
  });

  return { applyManualPriceRange, setAutoScale, applyViewRange };
}
