(() => {
  const FIB_LEVELS = [
    { r: 0, color: "#848e9c" },
    { r: 0.236, color: "#f6465d" },
    { r: 0.382, color: "#f0b90b" },
    { r: 0.5, color: "#0ecb81" },
    { r: 0.618, color: "#38bdf8" },
    { r: 0.786, color: "#c084fc" },
    { r: 1, color: "#848e9c" },
  ];

  const DEFAULT_MARGINS = { top: 0.08, bottom: 0.22 };

  const state = {
    market: "futures",
    tf: "15m",
    showTrades: true,
    showLinks: true,
    showVolume: true,
    ema20: false,
    ema50: false,
    ema200: false,
    scaleMode: "normal",
    autoScale: true,
    days: 3,
    cache: {},
    priceLines: [],
    selectedTrade: null,
    hoveredTrade: null,
    currentCandles: [],
    candleSet: new Set(),
    tradeMapByTime: new Map(),
    allTrades: [],
    lastMarkerMode: null,
    // Unified filters (apply to BOTH chart and table!)
    filterSide: "ALL",
    filterOutcome: "ALL",
    filterSearch: "",
    filterSort: "newest",
    page: 1,
    pageSize: 5,
    // Vertical pan margins
    marginTop: DEFAULT_MARGINS.top,
    marginBottom: DEFAULT_MARGINS.bottom,
    panDrag: null,
    // Drawing tools & style
    tool: "cursor",
    drawColor: "#f0b90b",
    drawWidth: 2,
    drawStyle: "solid",
    showDrawings: true,
    drawings: [],
    draft: null,
    mousePos: null,
  };

  const chartCard = document.getElementById("chart-card");
  const container = document.getElementById("chart-container");
  const overlay = document.getElementById("overlay-canvas");
  const ctx = overlay.getContext("2d");
  const tooltipEl = document.getElementById("hover-tooltip");
  const styleBar = document.getElementById("draw-style-bar");
  const dsToolName = document.getElementById("ds-tool-name");
  const ohlcEl = document.getElementById("ohlc-values");
  const tbody = document.getElementById("trades-tbody");
  const tradesTitle = document.getElementById("trades-title");
  const kpiStrip = document.getElementById("kpi-strip");
  const pagerInfo = document.getElementById("pager-info");
  const prevBtn = document.getElementById("page-prev");
  const nextBtn = document.getElementById("page-next");
  const pageSizeSelect = document.getElementById("page-size-select");
  const banner = document.getElementById("selected-trade-banner");
  const clearBtn = document.getElementById("clear-lines");
  const utcClock = document.getElementById("utc-clock");

  const chart = LightweightCharts.createChart(container, {
    layout: {
      background: { type: "solid", color: "#0b0e11" },
      textColor: "#9aa4b2",
      fontSize: 13,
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
      rightOffset: 8,
    },
    handleScroll: {
      mouseWheel: true,
      pressedMouseMove: true,
      horzTouchDrag: true,
      vertTouchDrag: true,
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
  });

  const volumeSeries = chart.addHistogramSeries({
    priceFormat: { type: "volume" },
    priceScaleId: "",
  });
  volumeSeries.priceScale().applyOptions({
    scaleMargins: { top: 0.82, bottom: 0 },
  });

  const ema20Series = chart.addLineSeries({ color: "#38bdf8", lineWidth: 1.5, priceLineVisible: false, lastValueVisible: false });
  const ema50Series = chart.addLineSeries({ color: "#f0b90b", lineWidth: 1.5, priceLineVisible: false, lastValueVisible: false });
  const ema200Series = chart.addLineSeries({ color: "#c084fc", lineWidth: 1.8, priceLineVisible: false, lastValueVisible: false });

  const fmtNum = (n) => (n == null || Number.isNaN(n) ? "—" : Number(n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
  const fmtUtc = (sec) => (!sec ? "—" : new Date(sec * 1000).toISOString().slice(0, 16).replace("T", " "));
  const fmtShortTime = (sec) => (!sec ? "—" : new Date(sec * 1000).toISOString().slice(5, 16).replace("T", " "));
  const tfSeconds = (tf) => ({ "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400 }[tf] || 900);
  const snapTime = (ts, bucket) => Math.floor(ts / bucket) * bucket;
  const isLongSide = (side) => side === "BUY" || side === "LONG";

  function dashArray(style) {
    if (style === "dashed") return [8, 5];
    if (style === "dotted") return [2, 4];
    return [];
  }

  function hexToRgba(hex, alpha) {
    const h = hex.replace("#", "");
    const r = parseInt(h.slice(0, 2), 16) || 240;
    const g = parseInt(h.slice(2, 4), 16) || 185;
    const b = parseInt(h.slice(4, 6), 16) || 11;
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
  }

  function fmtDur(openSec, closeSec) {
    if (!openSec || !closeSec) return "open";
    const mins = Math.max(1, Math.round((closeSec - openSec) / 60));
    if (mins < 60) return `${mins}m`;
    const h = Math.floor(mins / 60);
    const m = mins % 60;
    return h < 24 ? `${h}h ${m}m` : `${Math.floor(h / 24)}d ${h % 24}h`;
  }

  function humanReason(reason, status) {
    if (status === "OPEN") return { label: "OPEN", cls: "pill-open", code: "OP" };
    const r = String(reason || status || "").toLowerCase();
    if (r.includes("tp") || r.includes("take_profit")) return { label: "Take Profit", cls: "pill-tp", code: "TP" };
    if (r.includes("sl") || r.includes("stop_loss")) return { label: "Stop Loss", cls: "pill-sl", code: "SL" };
    if (r.includes("lock")) return { label: "Profit Lock", cls: "pill-lock", code: "PL" };
    if (r.includes("force")) return { label: "Force Close", cls: "pill-open", code: "FC" };
    return { label: reason || status || "Closed", cls: "pill-open", code: "EX" };
  }

  function calcEma(cData, period) {
    if (cData.length < period) return [];
    const k = 2 / (period + 1);
    let sum = 0;
    for (let i = 0; i < period; i++) sum += cData[i].close;
    let prev = sum / period;
    const out = [{ time: cData[period - 1].time, value: Number(prev.toFixed(2)) }];
    for (let i = period; i < cData.length; i++) {
      prev = cData[i].close * k + prev * (1 - k);
      out.push({ time: cData[i].time, value: Number(prev.toFixed(2)) });
    }
    return out;
  }

  async function loadMarket(market, forceReload = false) {
    if (forceReload || !state.cache[market]) {
      const bust = forceReload ? `?t=${Date.now()}` : "";
      const [cRes, eRes] = await Promise.all([
        fetch(`./data/candles_${market}.json${bust}`),
        fetch(`./data/events_${market}.json${bust}`),
      ]);
      const candles = await cRes.json();
      const events = await eRes.json();
      const numbered = (events.trades || []).map((tr, idx) => ({ ...tr, seq: idx + 1 }));
      state.cache[market] = { candles, trades: numbered };
    }
    return state.cache[market];
  }

  // ---- Unified Trade Filter (used by BOTH Chart and Table) ----
  function matchesChartFilter(tr) {
    const long = isLongSide(tr.side);
    if (state.filterSide === "LONG" && !long) return false;
    if (state.filterSide === "SHORT" && long) return false;

    const r = String(tr.exit_reason || "").toLowerCase();
    if (state.filterOutcome === "TP" && !(r.includes("tp") || r.includes("take_profit"))) return false;
    if (state.filterOutcome === "SL" && !(r.includes("sl") || r.includes("stop_loss"))) return false;
    if (state.filterOutcome === "LOCK" && !r.includes("lock")) return false;
    return true;
  }

  function getChartTrades() {
    return state.allTrades.filter(matchesChartFilter);
  }

  function rebuildTradeMap() {
    const bucket = tfSeconds(state.tf);
    state.tradeMapByTime = new Map();
    if (!state.currentCandles.length) return;
    const minT = state.currentCandles[0].time;
    const maxT = state.currentCandles[state.currentCandles.length - 1].time;
    const pushMap = (key, val) => {
      if (!state.tradeMapByTime.has(key)) state.tradeMapByTime.set(key, []);
      state.tradeMapByTime.get(key).push(val);
    };

    for (const tr of getChartTrades()) {
      const tOpen = snapTime(tr.open_time, bucket);
      if (tOpen >= minT && tOpen <= maxT && state.candleSet.has(tOpen)) {
        pushMap(tOpen, { kind: "ENTRY", trade: tr });
      }
      if (tr.close_time) {
        const tClose = snapTime(tr.close_time, bucket);
        if (tClose >= minT && tClose <= maxT && state.candleSet.has(tClose)) {
          pushMap(tClose, { kind: humanReason(tr.exit_reason, tr.status).code, trade: tr });
        }
      }
    }
  }

  // ---- Smart Density Markers (larger crisp font & clean zoom-out) ----
  function refreshMarkers(force = false) {
    if (!state.showTrades || !state.currentCandles.length) {
      if (state.lastMarkerMode !== "OFF" || force) {
        candleSeries.setMarkers([]);
        state.lastMarkerMode = "OFF";
      }
      return;
    }

    const lr = chart.timeScale().getVisibleLogicalRange();
    const visibleBars = lr ? (lr.to - lr.from) : 200;
    const isHighTf = state.tf === "1d" || state.tf === "4h";
    const mode = isHighTf ? "AGG" : visibleBars > 230 ? "COMPACT" : "FULL";
    if (!force && mode === state.lastMarkerMode) return;
    state.lastMarkerMode = mode;

    const bucket = tfSeconds(state.tf);
    const minT = state.currentCandles[0].time;
    const maxT = state.currentCandles[state.currentCandles.length - 1].time;
    const visibleTrades = getChartTrades();
    const markers = [];

    if (mode === "AGG") {
      const byBar = new Map();
      for (const tr of visibleTrades) {
        const t = snapTime(tr.open_time, bucket);
        if (t < minT || t > maxT || !state.candleSet.has(t)) continue;
        if (!byBar.has(t)) byBar.set(t, { count: 0, pnl: 0 });
        const b = byBar.get(t);
        b.count++;
        b.pnl += tr.pnl || 0;
      }
      for (const [t, b] of byBar.entries()) {
        markers.push({
          time: t,
          position: b.pnl >= 0 ? "belowBar" : "aboveBar",
          color: b.pnl >= 0 ? "#0ecb81" : "#f6465d",
          shape: "circle",
          size: 2,
          text: b.count > 1 ? `${b.count}` : "",
        });
      }
    } else {
      for (const tr of visibleTrades) {
        const tOpen = snapTime(tr.open_time, bucket);
        if (tOpen >= minT && tOpen <= maxT && state.candleSet.has(tOpen)) {
          const isLong = isLongSide(tr.side);
          markers.push({
            time: tOpen,
            position: isLong ? "belowBar" : "aboveBar",
            color: isLong ? "#0ecb81" : "#f6465d",
            shape: isLong ? "arrowUp" : "arrowDown",
            size: 2,
            text: mode === "FULL" ? `#${tr.seq}` : "",
          });
        }
        if (tr.close_time) {
          const tClose = snapTime(tr.close_time, bucket);
          if (tClose >= minT && tClose <= maxT && state.candleSet.has(tClose)) {
            const win = (tr.pnl || 0) >= 0;
            const rInfo = humanReason(tr.exit_reason, tr.status);
            markers.push({
              time: tClose,
              position: win ? "aboveBar" : "belowBar",
              color: win ? "#0ecb81" : "#f6465d",
              shape: "circle",
              size: 2,
              text: mode === "FULL" ? rInfo.code : "",
            });
          }
        }
      }
    }

    markers.sort((a, b) => a.time - b.time);
    candleSeries.setMarkers(markers);
  }

  // ---- Canvas Overlay ----
  function syncOverlaySize() {
    const dpr = window.devicePixelRatio || 1;
    const w = container.clientWidth;
    const h = container.clientHeight;
    if (overlay.width !== Math.round(w * dpr) || overlay.height !== Math.round(h * dpr)) {
      overlay.width = Math.round(w * dpr);
      overlay.height = Math.round(h * dpr);
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  function getPriceAxisWidth() {
    try {
      const w = chart.priceScale("right").width();
      if (w && w > 20) return w;
    } catch (_) {}
    return 84;
  }

  function timeToX(ts) {
    const bucket = tfSeconds(state.tf);
    const snapped = snapTime(ts, bucket);
    let x = chart.timeScale().timeToCoordinate(snapped);
    if (x != null) return x;
    const range = chart.timeScale().getVisibleRange();
    if (!range || range.to === range.from) return null;
    const plotW = container.clientWidth - getPriceAxisWidth();
    return ((ts - range.from) / (range.to - range.from)) * plotW;
  }

  function priceToY(p) {
    if (p == null) return null;
    return candleSeries.priceToCoordinate(p);
  }

  function pointToData(x, y) {
    let t = chart.timeScale().coordinateToTime(x);
    if (t == null) {
      const range = chart.timeScale().getVisibleRange();
      const plotW = Math.max(1, container.clientWidth - getPriceAxisWidth());
      if (range) t = Math.round(range.from + (x / plotW) * (range.to - range.from));
    }
    const p = candleSeries.coordinateToPrice(y);
    if (t == null || p == null) return null;
    return { time: Number(t), price: Number(p) };
  }

  function drawPositionBox(tr, isSelected) {
    const x1 = timeToX(tr.open_time);
    const x2Raw = tr.close_time ? timeToX(tr.close_time) : timeToX(state.currentCandles[state.currentCandles.length - 1]?.time || tr.open_time);
    if (x1 == null || x2Raw == null) return;
    const x2 = Math.max(x2Raw, x1 + 18);
    const yEntry = priceToY(tr.entry);
    const yExit = priceToY(tr.exit || tr.entry);
    const yTp = tr.tp ? priceToY(tr.tp) : null;
    const ySl = tr.sl ? priceToY(tr.sl) : null;
    if (yEntry == null) return;

    if (yTp != null) {
      ctx.fillStyle = isSelected ? "rgba(14, 203, 129, 0.16)" : "rgba(14, 203, 129, 0.10)";
      ctx.fillRect(x1, Math.min(yEntry, yTp), x2 - x1, Math.abs(yTp - yEntry));
      ctx.strokeStyle = "rgba(14, 203, 129, 0.65)";
      ctx.lineWidth = 1;
      ctx.setLineDash([4, 3]);
      ctx.strokeRect(x1, Math.min(yEntry, yTp), x2 - x1, Math.abs(yTp - yEntry));
    }

    if (ySl != null) {
      ctx.fillStyle = isSelected ? "rgba(246, 70, 93, 0.16)" : "rgba(246, 70, 93, 0.10)";
      ctx.fillRect(x1, Math.min(yEntry, ySl), x2 - x1, Math.abs(ySl - yEntry));
      ctx.strokeStyle = "rgba(246, 70, 93, 0.65)";
      ctx.lineWidth = 1;
      ctx.setLineDash([4, 3]);
      ctx.strokeRect(x1, Math.min(yEntry, ySl), x2 - x1, Math.abs(ySl - yEntry));
    }

    if (yExit != null) {
      const win = (tr.pnl || 0) >= 0;
      ctx.setLineDash([]);
      ctx.strokeStyle = win ? "#0ecb81" : "#f6465d";
      ctx.lineWidth = 2.4;
      ctx.beginPath();
      ctx.moveTo(x1, yEntry);
      ctx.lineTo(x2Raw, yExit);
      ctx.stroke();

      ctx.fillStyle = "#f0b90b";
      ctx.beginPath();
      ctx.arc(x1, yEntry, 4.5, 0, Math.PI * 2);
      ctx.fill();

      ctx.fillStyle = win ? "#0ecb81" : "#f6465d";
      ctx.beginPath();
      ctx.arc(x2Raw, yExit, 4.5, 0, Math.PI * 2);
      ctx.fill();

      const midX = (x1 + x2Raw) / 2;
      const midY = (yEntry + yExit) / 2 - 15;
      const label = `#${tr.seq} ${tr.pnl >= 0 ? "+" : ""}$${fmtNum(tr.pnl)}`;
      ctx.font = "700 12px -apple-system, sans-serif";
      const tw = ctx.measureText(label).width + 14;
      ctx.fillStyle = win ? "rgba(14, 203, 129, 0.94)" : "rgba(246, 70, 93, 0.94)";
      ctx.beginPath();
      ctx.roundRect(midX - tw / 2, midY - 11, tw, 20, 5);
      ctx.fill();
      ctx.fillStyle = "#0b0e11";
      ctx.fillText(label, midX - tw / 2 + 7, midY + 3);
    }
  }

  function drawUserShape(d, isDraft = false) {
    const plotW = container.clientWidth - getPriceAxisWidth();
    const plotH = container.clientHeight - 28;
    const col = d.color || "#f0b90b";
    const lw = d.width || 2;
    const dash = isDraft ? [5, 4] : dashArray(d.style || "solid");
    ctx.save();

    if (d.type === "hline") {
      const y = priceToY(d.p1.price);
      if (y == null) { ctx.restore(); return; }
      ctx.strokeStyle = col;
      ctx.lineWidth = lw;
      ctx.setLineDash(dash);
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(plotW, y);
      ctx.stroke();
      ctx.setLineDash([]);
      const txt = `$${fmtNum(d.p1.price)}`;
      ctx.font = "700 11.5px -apple-system, sans-serif";
      const tw = ctx.measureText(txt).width + 10;
      ctx.fillStyle = col;
      ctx.fillRect(plotW - tw, y - 9, tw, 18);
      ctx.fillStyle = "#0b0e11";
      ctx.fillText(txt, plotW - tw + 5, y + 4);
      ctx.restore();
      return;
    }

    if (d.type === "vline") {
      const x = timeToX(d.p1.time);
      if (x == null) { ctx.restore(); return; }
      ctx.strokeStyle = col;
      ctx.lineWidth = lw;
      ctx.setLineDash(dash);
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, plotH);
      ctx.stroke();
      ctx.restore();
      return;
    }

    if (d.type === "text") {
      const x = timeToX(d.p1.time);
      const y = priceToY(d.p1.price);
      if (x == null || y == null) { ctx.restore(); return; }
      ctx.font = `700 ${11 + lw}px -apple-system, sans-serif`;
      const tw = ctx.measureText(d.text).width + 14;
      ctx.fillStyle = col;
      ctx.beginPath();
      ctx.roundRect(x, y - 13, tw, 24, 5);
      ctx.fill();
      ctx.fillStyle = "#0b0e11";
      ctx.fillText(d.text, x + 7, y + 3);
      ctx.restore();
      return;
    }

    if (!d.p1 || !d.p2) { ctx.restore(); return; }
    const x1 = timeToX(d.p1.time);
    const y1 = priceToY(d.p1.price);
    const x2 = timeToX(d.p2.time);
    const y2 = priceToY(d.p2.price);
    if (x1 == null || y1 == null || x2 == null || y2 == null) { ctx.restore(); return; }

    if (d.type === "trend" || d.type === "ray") {
      ctx.strokeStyle = col;
      ctx.lineWidth = lw;
      ctx.setLineDash(dash);
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      if (d.type === "ray" && Math.abs(x2 - x1) > 1) {
        const slope = (y2 - y1) / (x2 - x1);
        const endX = x2 >= x1 ? plotW : 0;
        ctx.lineTo(endX, y1 + slope * (endX - x1));
      } else {
        ctx.lineTo(x2, y2);
      }
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = col;
      [ [x1, y1], [x2, y2] ].forEach(([px, py]) => {
        ctx.beginPath();
        ctx.arc(px, py, 3.5, 0, Math.PI * 2);
        ctx.fill();
      });
    } else if (d.type === "fib") {
      const leftX = Math.min(x1, x2);
      const rightX = Math.max(x1, x2, leftX + 60);
      const diff = d.p2.price - d.p1.price;
      ctx.font = "600 11px -apple-system, sans-serif";
      FIB_LEVELS.forEach(({ r, color }) => {
        const lvlPrice = d.p2.price - diff * r;
        const y = priceToY(lvlPrice);
        if (y == null) return;
        ctx.strokeStyle = color;
        ctx.lineWidth = r === 0.5 || r === 0.618 ? Math.max(1.5, lw) : Math.max(1, lw - 0.5);
        ctx.setLineDash(r === 0 || r === 1 ? [] : dash.length ? dash : [4, 3]);
        ctx.beginPath();
        ctx.moveTo(leftX, y);
        ctx.lineTo(rightX, y);
        ctx.stroke();
        ctx.fillStyle = color;
        ctx.fillText(`${(r * 100).toFixed(1)}% ($${fmtNum(lvlPrice)})`, leftX + 4, y - 3);
      });
    } else if (d.type === "box") {
      const rx = Math.min(x1, x2);
      const ry = Math.min(y1, y2);
      const rw = Math.abs(x2 - x1);
      const rh = Math.abs(y2 - y1);
      ctx.fillStyle = hexToRgba(col, 0.14);
      ctx.strokeStyle = col;
      ctx.lineWidth = lw;
      ctx.setLineDash(dash);
      ctx.fillRect(rx, ry, rw, rh);
      ctx.strokeRect(rx, ry, rw, rh);
    } else if (d.type === "ruler") {
      const diff = d.p2.price - d.p1.price;
      const pct = d.p1.price ? (diff / d.p1.price) * 100 : 0;
      const up = diff >= 0;
      const rx = Math.min(x1, x2);
      const ry = Math.min(y1, y2);
      const rw = Math.abs(x2 - x1);
      const rh = Math.abs(y2 - y1);
      const rCol = col === "#f0b90b" ? (up ? "#0ecb81" : "#f6465d") : col;
      ctx.fillStyle = hexToRgba(rCol, 0.16);
      ctx.strokeStyle = rCol;
      ctx.lineWidth = lw;
      ctx.setLineDash(dash);
      ctx.fillRect(rx, ry, rw, rh);
      ctx.strokeRect(rx, ry, rw, rh);

      const dur = fmtDur(Math.min(d.p1.time, d.p2.time), Math.max(d.p1.time, d.p2.time));
      const bars = Math.max(1, Math.round(Math.abs(d.p2.time - d.p1.time) / tfSeconds(state.tf)));
      const label = `${diff >= 0 ? "+" : ""}$${fmtNum(diff)} (${pct >= 0 ? "+" : ""}${pct.toFixed(2)}%) · ${bars} bars (${dur})`;
      ctx.font = "700 11.5px -apple-system, sans-serif";
      const tw = ctx.measureText(label).width + 14;
      const bx = Math.max(8, Math.min(plotW - tw - 8, rx + rw / 2 - tw / 2));
      const by = up ? Math.max(10, ry - 25) : Math.min(plotH - 25, ry + rh + 6);
      ctx.fillStyle = rCol;
      ctx.beginPath();
      ctx.roundRect(bx, by, tw, 21, 5);
      ctx.fill();
      ctx.fillStyle = "#0b0e11";
      ctx.fillText(label, bx + 7, by + 14);
    }
    ctx.restore();
  }

  function redrawOverlay() {
    syncOverlaySize();
    const w = container.clientWidth;
    const h = container.clientHeight;
    const plotW = Math.max(0, w - getPriceAxisWidth());
    const plotH = Math.max(0, h - 28);
    ctx.clearRect(0, 0, w, h);

    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 0, plotW, plotH);
    ctx.clip();

    // 1. Subtle Trade Connector Lines (filtered!)
    if (state.showTrades && state.showLinks && state.tf !== "1d") {
      const range = chart.timeScale().getVisibleRange();
      if (range) {
        for (const tr of getChartTrades()) {
          if (!tr.close_time || !tr.entry || !tr.exit) continue;
          if (tr.close_time < range.from - 86400 || tr.open_time > range.to + 86400) continue;
          if (state.selectedTrade && tr.id === state.selectedTrade.id) continue;
          if (state.hoveredTrade && tr.id === state.hoveredTrade.id) continue;

          const x1 = timeToX(tr.open_time);
          const y1 = priceToY(tr.entry);
          const x2 = timeToX(tr.close_time);
          const y2 = priceToY(tr.exit);
          if (x1 == null || y1 == null || x2 == null || y2 == null) continue;

          const win = (tr.pnl || 0) >= 0;
          ctx.save();
          ctx.strokeStyle = win ? "rgba(14, 203, 129, 0.55)" : "rgba(246, 70, 93, 0.55)";
          ctx.lineWidth = 1.4;
          ctx.setLineDash([4, 3]);
          ctx.beginPath();
          ctx.moveTo(x1, y1);
          ctx.lineTo(x2, y2);
          ctx.stroke();
          ctx.setLineDash([]);
          ctx.fillStyle = "#f0b90b";
          ctx.beginPath();
          ctx.arc(x1, y1, 3, 0, Math.PI * 2);
          ctx.fill();
          ctx.fillStyle = win ? "#0ecb81" : "#f6465d";
          ctx.beginPath();
          ctx.arc(x2, y2, 3, 0, Math.PI * 2);
          ctx.fill();
          ctx.restore();
        }
      }
    }

    // 2. Highlighted Position Box
    if (state.hoveredTrade && (!state.selectedTrade || state.hoveredTrade.id !== state.selectedTrade.id)) {
      drawPositionBox(state.hoveredTrade, false);
    }
    if (state.selectedTrade) {
      drawPositionBox(state.selectedTrade, true);
    }

    // 3. User Drawings
    if (state.showDrawings) {
      for (const d of state.drawings) drawUserShape(d, false);
      if (state.draft) drawUserShape(state.draft, true);
    }

    // 4. Live Crosshair + Price Badge in Drawing Mode
    if (state.tool !== "cursor" && state.mousePos) {
      const { x, y } = state.mousePos;
      ctx.save();
      ctx.strokeStyle = hexToRgba(state.drawColor, 0.65);
      ctx.lineWidth = 1;
      ctx.setLineDash([4, 4]);
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, plotH);
      ctx.moveTo(0, y);
      ctx.lineTo(plotW, y);
      ctx.stroke();
      ctx.setLineDash([]);

      const p = candleSeries.coordinateToPrice(y);
      if (p != null) {
        const txt = `$${fmtNum(p)}`;
        ctx.font = "700 11.5px -apple-system, sans-serif";
        const tw = ctx.measureText(txt).width + 10;
        ctx.fillStyle = state.drawColor;
        ctx.fillRect(plotW - tw, y - 9, tw, 18);
        ctx.fillStyle = "#0b0e11";
        ctx.fillText(txt, plotW - tw + 5, y + 4);
      }
      ctx.restore();
    }

    ctx.restore();
  }

  // ---- Native 2D Pan & Auto-Scale Sync (Binance / TradingView style) ----
  const autoScaleBtn = document.getElementById("btn-auto-scale");

  function setAutoScale(enabled) {
    state.autoScale = enabled;
    autoScaleBtn.classList.toggle("active", enabled);
    chart.priceScale("right").applyOptions({
      autoScale: enabled,
      scaleMargins: { ...DEFAULT_MARGINS },
    });
    requestAnimationFrame(redrawOverlay);
  }

  function resetVerticalPan() {
    setAutoScale(true);
  }

  let dragTrack = null;

  container.addEventListener("pointerdown", (e) => {
    if (state.tool !== "cursor" || e.button !== 0) return;
    const rect = container.getBoundingClientRect();
    const relX = e.clientX - rect.left;
    const onPriceAxis = relX >= rect.width - (getPriceAxisWidth() + 8);
    dragTrack = { startX: e.clientX, startY: e.clientY, onPriceAxis };
  });

  window.addEventListener("pointermove", (e) => {
    if (!dragTrack) return;
    const dx = Math.abs(e.clientX - dragTrack.startX);
    const dy = Math.abs(e.clientY - dragTrack.startY);

    // Dragging the right price axis or dragging vertically unlocks Auto-Scale for free 2D pan
    if (dragTrack.onPriceAxis && dy > 4 && state.autoScale) {
      state.autoScale = false;
      autoScaleBtn.classList.remove("active");
    } else if (!dragTrack.onPriceAxis && state.autoScale && dy > 16 && dy > dx * 1.3) {
      state.autoScale = false;
      autoScaleBtn.classList.remove("active");
      chart.priceScale("right").applyOptions({ autoScale: false });
    }
    requestAnimationFrame(redrawOverlay);
  });

  window.addEventListener("pointerup", () => {
    dragTrack = null;
  });

  container.addEventListener("dblclick", (e) => {
    const rect = container.getBoundingClientRect();
    if (e.clientX - rect.left >= rect.width - (getPriceAxisWidth() + 8)) {
      setAutoScale(true);
    }
  });

  // ---- Apply View Range ----
  function applyViewRange() {
    if (!state.currentCandles.length) return;
    if (state.days <= 0) {
      chart.timeScale().fitContent();
      requestAnimationFrame(() => { refreshMarkers(); redrawOverlay(); });
      return;
    }
    const bucket = tfSeconds(state.tf);
    const span = Math.max(state.days * 86400, bucket * 30);
    const to = state.currentCandles[state.currentCandles.length - 1].time + bucket * 4;
    const from = Math.max(state.currentCandles[0].time, to - span);
    chart.timeScale().setVisibleRange({ from, to });
    requestAnimationFrame(() => { refreshMarkers(); redrawOverlay(); });
  }

  // ---- Trade Selection ----
  function clearTradeLines() {
    state.priceLines.forEach((l) => candleSeries.removePriceLine(l));
    state.priceLines = [];
    state.selectedTrade = null;
    clearBtn.style.display = "none";
    banner.textContent = "Drag chart in any direction (← → ↑ ↓) · Scroll to zoom · Click any position to inspect.";
    document.querySelectorAll("#trades-tbody tr.selected").forEach((r) => r.classList.remove("selected"));
    redrawOverlay();
  }

  function selectTrade(tr, zoomToTrade = true) {
    if (!tr) return;
    clearTradeLines();
    state.selectedTrade = tr;
    clearBtn.style.display = "inline-block";

    const row = tbody.querySelector(`tr[data-id="${CSS.escape(tr.id)}"]`);
    if (row) row.classList.add("selected");

    if (tr.entry) {
      state.priceLines.push(candleSeries.createPriceLine({
        price: tr.entry, color: "#f0b90b", lineWidth: 2, lineStyle: 0, title: `#${tr.seq} ENTRY $${fmtNum(tr.entry)}`,
      }));
    }
    if (tr.tp) {
      state.priceLines.push(candleSeries.createPriceLine({
        price: tr.tp, color: "#0ecb81", lineWidth: 1, lineStyle: 2, title: `TP $${fmtNum(tr.tp)}`,
      }));
    }
    if (tr.sl) {
      state.priceLines.push(candleSeries.createPriceLine({
        price: tr.sl, color: "#f6465d", lineWidth: 1, lineStyle: 2, title: `SL $${fmtNum(tr.sl)}`,
      }));
    }

    if (zoomToTrade) {
      const bucket = tfSeconds(state.tf);
      const pad = bucket * 28;
      chart.timeScale().setVisibleRange({
        from: tr.open_time - pad,
        to: (tr.close_time || tr.open_time) + pad,
      });
    }

    const rInfo = humanReason(tr.exit_reason, tr.status);
    const pnlCls = tr.pnl >= 0 ? "up" : "down";
    banner.innerHTML = `
      <strong>#${tr.seq} ${tr.side}</strong> · ${fmtShortTime(tr.open_time)} → ${fmtShortTime(tr.close_time)} (${fmtDur(tr.open_time, tr.close_time)}) ·
      Entry <strong>$${fmtNum(tr.entry)}</strong> ·
      TP <strong class="up">${tr.tp ? "$" + fmtNum(tr.tp) : "—"}</strong> ·
      SL <strong class="down">${tr.sl ? "$" + fmtNum(tr.sl) : "—"}</strong> ·
      <span class="pill ${rInfo.cls}">${rInfo.label}</span> ·
      <strong class="${pnlCls}">${tr.pnl >= 0 ? "+" : ""}$${fmtNum(tr.pnl)}</strong>
    `;
    requestAnimationFrame(() => { refreshMarkers(); redrawOverlay(); });
  }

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

  function renderTooltip(time, point) {
    if (state.tool !== "cursor") {
      tooltipEl.style.display = "none";
      return;
    }
    const tradesHere = state.showTrades ? (state.tradeMapByTime.get(time) || []) : [];
    if (!tradesHere.length) {
      tooltipEl.style.display = "none";
      if (state.hoveredTrade) {
        state.hoveredTrade = null;
        redrawOverlay();
      }
      return;
    }

    const item = tradesHere[0];
    const tr = item.trade;
    if (!state.hoveredTrade || state.hoveredTrade.id !== tr.id) {
      state.hoveredTrade = tr;
      redrawOverlay();
    }

    const isLong = isLongSide(tr.side);
    const rInfo = humanReason(tr.exit_reason, tr.status);
    const pnlCls = tr.pnl >= 0 ? "up" : "down";
    const extraCount = tradesHere.length > 1 ? ` (+${tradesHere.length - 1})` : "";
    tooltipEl.innerHTML = `
      <div class="tt-head">
        <span class="pill ${isLong ? "pill-long" : "pill-short"}">#${tr.seq} ${tr.side} · ${item.kind}${extraCount}</span>
        <span class="${pnlCls}">${tr.pnl >= 0 ? "+" : ""}$${fmtNum(tr.pnl)}</span>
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
    let top = point.y - th / 2;
    top = Math.max(10, Math.min(container.clientHeight - th - 10, top));
    tooltipEl.style.left = `${Math.max(8, left)}px`;
    tooltipEl.style.top = `${top}px`;
  }

  // ---- Filtered + Paginated Trades Table ----
  function getFilteredTrades() {
    const q = state.filterSearch.trim().toLowerCase();
    const list = getChartTrades().filter((tr) => {
      if (!q) return true;
      const hay = `#${tr.seq} ${tr.side} ${fmtUtc(tr.open_time)} ${tr.entry} ${tr.exit} ${tr.exit_reason || ""}`.toLowerCase();
      return hay.includes(q);
    });

    if (state.filterSort === "newest") list.sort((a, b) => b.open_time - a.open_time);
    else if (state.filterSort === "oldest") list.sort((a, b) => a.open_time - b.open_time);
    else if (state.filterSort === "best") list.sort((a, b) => (b.pnl || 0) - (a.pnl || 0));
    else if (state.filterSort === "worst") list.sort((a, b) => (a.pnl || 0) - (b.pnl || 0));
    return list;
  }

  function renderTable() {
    const filtered = getFilteredTrades();
    const total = filtered.length;
    const wins = filtered.filter((t) => (t.pnl || 0) > 0).length;
    const losses = filtered.filter((t) => (t.pnl || 0) < 0).length;
    const netPnl = filtered.reduce((acc, t) => acc + (t.pnl || 0), 0);
    const wr = total ? ((wins / total) * 100).toFixed(1) : "0.0";

    tradesTitle.textContent = `${state.market.toUpperCase()} Positions`;
    kpiStrip.innerHTML = `
      <span class="kpi-chip">Shown<strong>${total}</strong></span>
      <span class="kpi-chip">Win Rate<strong class="${Number(wr) >= 50 ? "up" : "down"}">${wr}%</strong></span>
      <span class="kpi-chip">W / L<strong><span class="up">${wins}</span> / <span class="down">${losses}</span></strong></span>
      <span class="kpi-chip">Net PnL<strong class="${netPnl >= 0 ? "up" : "down"}">${netPnl >= 0 ? "+" : ""}$${fmtNum(netPnl)}</strong></span>
    `;

    const pages = Math.max(1, Math.ceil(total / state.pageSize));
    state.page = Math.min(Math.max(1, state.page), pages);
    const start = (state.page - 1) * state.pageSize;
    const slice = filtered.slice(start, start + state.pageSize);

    tbody.innerHTML = slice.length
      ? slice.map((tr) => {
          const isLong = isLongSide(tr.side);
          const pnlCls = tr.pnl > 0 ? "up" : tr.pnl < 0 ? "down" : "";
          const rInfo = humanReason(tr.exit_reason, tr.status);
          const selCls = state.selectedTrade && state.selectedTrade.id === tr.id ? "selected" : "";
          return `
            <tr data-id="${tr.id}" class="${selCls}">
              <td><strong>#${tr.seq}</strong></td>
              <td><span class="pill ${isLong ? "pill-long" : "pill-short"}">${tr.side}</span></td>
              <td>${fmtShortTime(tr.open_time)} → ${fmtShortTime(tr.close_time)}<span class="sub-val">${fmtDur(tr.open_time, tr.close_time)}</span></td>
              <td>$${fmtNum(tr.entry)} → <strong>${tr.exit ? "$" + fmtNum(tr.exit) : "—"}</strong></td>
              <td><span class="up">${tr.tp ? "$" + fmtNum(tr.tp) : "—"}</span> / <span class="down">${tr.sl ? "$" + fmtNum(tr.sl) : "—"}</span></td>
              <td><span class="pill ${rInfo.cls}">${rInfo.label}</span></td>
              <td class="${pnlCls}"><strong>${tr.pnl >= 0 ? "+" : ""}$${fmtNum(tr.pnl)}</strong></td>
            </tr>`;
        }).join("")
      : `<tr><td colspan="7" style="text-align:center;color:var(--muted);padding:16px;">No positions match the current filter.</td></tr>`;

    pagerInfo.textContent = total
      ? `Showing ${start + 1}–${Math.min(start + state.pageSize, total)} of ${total} · Page ${state.page} / ${pages}`
      : "0 results";
    prevBtn.disabled = state.page <= 1;
    nextBtn.disabled = state.page >= pages;

    tbody.querySelectorAll("tr[data-id]").forEach((row) => {
      row.addEventListener("click", () => {
        const tr = state.allTrades.find((x) => x.id === row.dataset.id);
        selectTrade(tr, true);
      });
    });
  }

  function applyChartFilters() {
    state.page = 1;
    rebuildTradeMap();
    refreshMarkers(true);
    renderTable();
    redrawOverlay();
  }

  // ---- Main Render ----
  async function render(forceReload = false) {
    clearTradeLines();
    tooltipEl.style.display = "none";
    const { candles, trades } = await loadMarket(state.market, forceReload);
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
    volumeSeries.setData(state.showVolume ? vData : []);
    ema20Series.setData(state.ema20 ? calcEma(cData, 20) : []);
    ema50Series.setData(state.ema50 ? calcEma(cData, 50) : []);
    ema200Series.setData(state.ema200 ? calcEma(cData, 200) : []);
    if (cData.length) updateLegend(cData[cData.length - 1]);

    resetVerticalPan();
    rebuildTradeMap();
    applyViewRange();
    refreshMarkers(true);
    state.page = 1;
    renderTable();
  }

  // ---- Drawing Tools + Style Bar ----
  function setTool(tool) {
    state.tool = tool;
    state.draft = null;
    state.mousePos = null;
    document.querySelectorAll("#draw-rail .rail-btn[data-tool]").forEach((b) => {
      b.classList.toggle("active", b.dataset.tool === tool);
    });
    overlay.classList.toggle("drawing-mode", tool !== "cursor");

    const names = {
      trend: "Trend Line",
      ray: "Ray Line",
      hline: "H-Line",
      vline: "V-Line",
      fib: "Fibonacci",
      box: "Zone Box",
      ruler: "Measure",
      text: "Text Note",
    };
    if (names[tool]) {
      dsToolName.textContent = names[tool];
      styleBar.style.display = "flex";
      tooltipEl.style.display = "none";
    } else {
      styleBar.style.display = "none";
    }
    redrawOverlay();
  }

  overlay.addEventListener("contextmenu", (e) => {
    if (state.tool !== "cursor") {
      e.preventDefault();
      setTool("cursor");
    }
  });

  overlay.addEventListener("click", (e) => {
    if (state.tool === "cursor") return;
    const rect = overlay.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    const pt = pointToData(x, y);
    if (!pt) return;

    const styleProps = { color: state.drawColor, width: state.drawWidth, style: state.drawStyle };

    if (state.tool === "hline" || state.tool === "vline") {
      state.drawings.push({ type: state.tool, p1: pt, ...styleProps });
      setTool("cursor");
      return;
    }

    if (state.tool === "text") {
      const txt = window.prompt("Chart note text:");
      if (txt && txt.trim()) {
        state.drawings.push({ type: "text", p1: pt, text: txt.trim(), ...styleProps });
      }
      setTool("cursor");
      return;
    }

    if (!state.draft) {
      state.draft = { type: state.tool, p1: pt, p2: pt, ...styleProps };
    } else {
      state.drawings.push({ ...state.draft, p2: pt, ...styleProps });
      state.draft = null;
      setTool("cursor");
    }
    redrawOverlay();
  });

  overlay.addEventListener("mousemove", (e) => {
    if (state.tool === "cursor") return;
    const rect = overlay.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    state.mousePos = { x, y };
    if (state.draft) {
      const pt = pointToData(x, y);
      if (pt) state.draft.p2 = pt;
    }
    redrawOverlay();
  });

  overlay.addEventListener("mouseleave", () => {
    if (state.mousePos) {
      state.mousePos = null;
      redrawOverlay();
    }
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (state.tool !== "cursor") setTool("cursor");
      else if (state.selectedTrade) clearTradeLines();
    } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && state.drawings.length) {
      state.drawings.pop();
      redrawOverlay();
    }
  });

  // ---- Style Bar Controls ----
  document.querySelectorAll("#ds-colors .swatch").forEach((s) => {
    s.addEventListener("click", () => {
      document.querySelectorAll("#ds-colors .swatch").forEach((x) => x.classList.remove("active"));
      s.classList.add("active");
      state.drawColor = s.dataset.color;
      if (state.draft) state.draft.color = state.drawColor;
      redrawOverlay();
    });
  });

  document.querySelectorAll("#ds-widths .btn").forEach((b) => {
    b.addEventListener("click", () => {
      document.querySelectorAll("#ds-widths .btn").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      state.drawWidth = Number(b.dataset.width);
      if (state.draft) state.draft.width = state.drawWidth;
      redrawOverlay();
    });
  });

  document.querySelectorAll("#ds-styles .btn").forEach((b) => {
    b.addEventListener("click", () => {
      document.querySelectorAll("#ds-styles .btn").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      state.drawStyle = b.dataset.style;
      if (state.draft) state.draft.style = state.drawStyle;
      redrawOverlay();
    });
  });

  // ---- Chart Subscriptions ----
  chart.subscribeCrosshairMove((param) => {
    if (!param || !param.time || !param.point) {
      tooltipEl.style.display = "none";
      if (state.hoveredTrade) {
        state.hoveredTrade = null;
        redrawOverlay();
      }
      return;
    }
    const bar = state.currentCandles.find((b) => b.time === param.time);
    if (bar) updateLegend(bar);
    renderTooltip(param.time, param.point);
  });

  chart.subscribeClick((param) => {
    if (state.tool !== "cursor" || !param || !param.time) return;
    const tradesHere = state.tradeMapByTime.get(param.time);
    if (tradesHere && tradesHere.length) {
      selectTrade(tradesHere[0].trade, false);
    }
  });

  chart.timeScale().subscribeVisibleTimeRangeChange(() => {
    requestAnimationFrame(() => {
      refreshMarkers();
      redrawOverlay();
    });
  });

  container.addEventListener("wheel", () => requestAnimationFrame(redrawOverlay), { passive: true });
  container.addEventListener("pointermove", (e) => {
    if (e.buttons) requestAnimationFrame(redrawOverlay);
  });

  // ---- Controls Wiring ----
  document.querySelectorAll("#draw-rail .rail-btn[data-tool]").forEach((b) => {
    b.addEventListener("click", () => setTool(b.dataset.tool));
  });

  document.getElementById("btn-undo-drawing").addEventListener("click", () => {
    state.drawings.pop();
    redrawOverlay();
  });

  const toggleDrawBtn = document.getElementById("btn-toggle-drawings");
  toggleDrawBtn.addEventListener("click", () => {
    state.showDrawings = !state.showDrawings;
    toggleDrawBtn.classList.toggle("muted-off", !state.showDrawings);
    redrawOverlay();
  });

  document.getElementById("btn-clear-drawings").addEventListener("click", () => {
    state.drawings = [];
    state.draft = null;
    redrawOverlay();
  });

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
      applyViewRange();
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
      requestAnimationFrame(redrawOverlay);
    });
  });

  autoScaleBtn.addEventListener("click", () => {
    setAutoScale(!state.autoScale);
  });

  // Unified Chart + Table Filter Pills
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
      else if (mode === "markers") { refreshMarkers(true); redrawOverlay(); }
      else redrawOverlay();
    });
  };
  bindToggle("toggle-trades", "showTrades", "Positions", "toggle-on", "markers");
  bindToggle("toggle-links", "showLinks", "Links", "toggle-on", "overlay");
  bindToggle("toggle-volume", "showVolume", "Vol", "toggle-on", "render");
  bindToggle("toggle-ema20", "ema20", "EMA 20", "ema-20-on", "render");
  bindToggle("toggle-ema50", "ema50", "EMA 50", "ema-50-on", "render");
  bindToggle("toggle-ema200", "ema200", "EMA 200", "ema-200-on", "render");

  document.getElementById("filter-search").addEventListener("input", (e) => {
    state.filterSearch = e.target.value;
    state.page = 1;
    renderTable();
  });

  document.getElementById("filter-sort").addEventListener("change", (e) => {
    state.filterSort = e.target.value;
    state.page = 1;
    renderTable();
  });

  pageSizeSelect.addEventListener("change", (e) => {
    state.pageSize = Number(e.target.value);
    state.page = 1;
    renderTable();
  });

  prevBtn.addEventListener("click", () => {
    if (state.page > 1) { state.page--; renderTable(); }
  });
  nextBtn.addEventListener("click", () => {
    state.page++;
    renderTable();
  });

  clearBtn.addEventListener("click", clearTradeLines);

  document.getElementById("btn-refresh").addEventListener("click", () => {
    render(true);
  });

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

  document.getElementById("btn-fs").addEventListener("click", () => {
    if (!document.fullscreenElement) chartCard.requestFullscreen?.();
    else document.exitFullscreen?.();
  });

  const tickClock = () => {
    utcClock.textContent = new Date().toISOString().slice(11, 19) + " UTC";
  };
  tickClock();
  setInterval(tickClock, 1000);

  const resize = () => {
    chart.applyOptions({ width: container.clientWidth, height: container.clientHeight });
    requestAnimationFrame(redrawOverlay);
  };
  window.addEventListener("resize", resize);
  document.addEventListener("fullscreenchange", () => setTimeout(resize, 90));

  render();
})();
