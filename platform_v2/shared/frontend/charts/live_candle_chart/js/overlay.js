import {
  FIB_LEVELS,
  dashArray,
  fmtDur,
  fmtNum,
  fmtPnl,
  fmtShortTime,
  hexToRgba,
  humanReason,
  isLongSide,
  snapTime,
  tfSeconds,
} from "./utils.js";
import { getChartTrades } from "./state.js";

export function createOverlay({ state, chart, candleSeries, container, overlay }) {
  const ctx = overlay.getContext("2d");
  let badgeHitboxes = [];

  function hitTestBadge(x, y, pad = 5) {
    for (let i = badgeHitboxes.length - 1; i >= 0; i--) {
      const b = badgeHitboxes[i];
      if (x >= b.x - pad && x <= b.x + b.w + pad && y >= b.y - pad && y <= b.y + b.h + pad) {
        return b;
      }
    }
    return null;
  }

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
    const x = chart.timeScale().timeToCoordinate(snapped);
    if (x != null) return x;
    const range = chart.timeScale().getVisibleRange();
    if (!range || range.to === range.from) return null;
    const plotW = container.clientWidth - getPriceAxisWidth();
    return ((ts - range.from) / (range.to - range.from)) * plotW;
  }

  function priceToY(p) {
    return p == null ? null : candleSeries.priceToCoordinate(p);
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
    const isOpen = tr.status === "OPEN" || !tr.close_time;
    const lastBar = state.currentCandles[state.currentCandles.length - 1];
    const plotW = container.clientWidth - getPriceAxisWidth();
    const plotH = container.clientHeight - 28;

    // Clamp open/close timestamps to the last closed candle of the active timeframe
    // so brand-new trades or just-closed trades never extrapolate into empty space.
    const anchorOpenTime = lastBar ? Math.min(tr.open_time, lastBar.time) : tr.open_time;
    const x1 = timeToX(anchorOpenTime);
    if (x1 == null) return;

    const anchorCloseTime = !isOpen && lastBar ? Math.min(tr.close_time, lastBar.time) : tr.close_time;
    const x2Raw = isOpen
      ? plotW - 4
      : timeToX(anchorCloseTime);
    if (x2Raw == null) return;
    const x2 = Math.max(x2Raw, x1 + 24);
    const yEntry = priceToY(tr.entry);
    const livePrice = isOpen ? (lastBar?.close ?? tr.entry) : (tr.exit ?? tr.entry);
    const yExit = priceToY(livePrice);
    const yTp = tr.tp ? priceToY(tr.tp) : null;
    const ySl = tr.sl ? priceToY(tr.sl) : null;
    const yLock = tr.lock ? priceToY(tr.lock) : null;
    if (yEntry == null) return;

    if (isSelected) {
      ctx.save();
      ctx.fillStyle = "rgba(7, 9, 13, 0.74)";
      if (x1 > 0) ctx.fillRect(0, 0, x1, plotH);
      if (x2 < plotW) ctx.fillRect(x2, 0, plotW - x2, plotH);
      ctx.restore();
    }

    if (yTp != null) {
      ctx.fillStyle = isSelected ? "rgba(14, 203, 129, 0.16)" : isOpen ? "rgba(14, 203, 129, 0.11)" : "rgba(14, 203, 129, 0.10)";
      ctx.fillRect(x1, Math.min(yEntry, yTp), x2 - x1, Math.abs(yTp - yEntry));
      ctx.strokeStyle = "rgba(14, 203, 129, 0.65)";
      ctx.lineWidth = 1;
      ctx.setLineDash([4, 3]);
      ctx.strokeRect(x1, Math.min(yEntry, yTp), x2 - x1, Math.abs(yTp - yEntry));
    }

    if (yLock != null) {
      ctx.save();
      ctx.strokeStyle = "#38bdf8";
      ctx.lineWidth = 1.6;
      ctx.setLineDash([5, 3]);
      ctx.beginPath();
      ctx.moveTo(x1, yLock);
      ctx.lineTo(x2, yLock);
      ctx.stroke();
      ctx.restore();
    }

    if (ySl != null) {
      ctx.fillStyle = isSelected ? "rgba(246, 70, 93, 0.16)" : isOpen ? "rgba(246, 70, 93, 0.11)" : "rgba(246, 70, 93, 0.10)";
      ctx.fillRect(x1, Math.min(yEntry, ySl), x2 - x1, Math.abs(ySl - yEntry));
      ctx.strokeStyle = "rgba(246, 70, 93, 0.65)";
      ctx.lineWidth = 1;
      ctx.setLineDash([4, 3]);
      ctx.strokeRect(x1, Math.min(yEntry, ySl), x2 - x1, Math.abs(ySl - yEntry));
    }

    if (yExit != null) {
      const win = (tr.pnl || 0) >= 0;
      const rInfo = humanReason(tr.exit_reason, tr.status);
      ctx.setLineDash([]);

      if (isOpen) {
        // Crisp entry marker dot on the open candle + subtle horizontal live track
        ctx.fillStyle = "#f0b90b";
        ctx.strokeStyle = "#0b0e11";
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.arc(x1, yEntry, 4.5, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
      } else {
        ctx.strokeStyle = win ? "#0ecb81" : "#f6465d";
        ctx.lineWidth = 1.35;
        ctx.beginPath();
        ctx.moveTo(x1, yEntry);
        ctx.lineTo(x2Raw, yExit);
        ctx.stroke();

        ctx.fillStyle = "#f0b90b";
        ctx.beginPath();
        ctx.arc(x1, yEntry, 3.4, 0, Math.PI * 2);
        ctx.fill();

        ctx.fillStyle = win ? "#0ecb81" : "#f6465d";
        ctx.beginPath();
        ctx.arc(x2Raw, yExit, 3.4, 0, Math.PI * 2);
        ctx.fill();
      }

      const boxTopY = Math.min(...[yEntry, yTp, ySl, yExit].filter((v) => v != null));
      const boxMidX = (x1 + x2) / 2;
      const durText = isOpen
        ? fmtDur(tr.open_time, Math.max(tr.open_time, lastBar?.time || tr.open_time))
        : fmtDur(tr.open_time, tr.close_time);
      const headerText = isOpen
        ? `#${tr.seq} ${tr.side} · ${fmtShortTime(tr.open_time)} · OPEN · ${fmtPnl(tr.pnl)}`
        : `#${tr.seq} ${tr.side} · ${fmtShortTime(tr.open_time)} (${durText}) · ${rInfo.label} · ${fmtPnl(tr.pnl)}`;
      ctx.font = "700 11.5px Inter, -apple-system, sans-serif";
      const tw = ctx.measureText(headerText).width + 18;
      const bx = Math.max(8, Math.min(plotW - tw - 8, boxMidX - tw / 2));
      const by = Math.max(8, boxTopY - 26);

      ctx.fillStyle = "rgba(15, 19, 25, 0.96)";
      ctx.strokeStyle = isOpen ? "#f0b90b" : (win ? "#0ecb81" : "#f6465d");
      ctx.lineWidth = 1.3;
      ctx.beginPath();
      ctx.roundRect(bx, by, tw, 21, 5);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = isOpen ? "#f0b90b" : (win ? "#0ecb81" : "#f6465d");
      ctx.textAlign = "left";
      ctx.fillText(headerText, bx + 9, by + 14.5);
    }

    if (isSelected || isOpen) {
      const drawAxisTag = (y, text, bg, fg = "#0b0e11") => {
        if (y == null || y < 10 || y > plotH - 10) return;
        ctx.save();
        ctx.font = "700 10.5px Inter, -apple-system, sans-serif";
        const tw = ctx.measureText(text).width + 10;
        ctx.fillStyle = bg;
        ctx.beginPath();
        ctx.roundRect(plotW - tw - 4, y - 9, tw, 18, 4);
        ctx.fill();
        ctx.fillStyle = fg;
        ctx.textAlign = "left";
        ctx.fillText(text, plotW - tw + 1, y + 3.8);
        ctx.restore();
      };
      drawAxisTag(yEntry, "ENTRY", "#f0b90b");
      drawAxisTag(yTp, "TP", "#0ecb81");
      drawAxisTag(yLock, "LOCK", "#38bdf8");
      drawAxisTag(ySl, "SL", "#f6465d", "#ffffff");
    }
  }

  function drawUserShape(d, isDraft = false, isSelected = false) {
    const plotW = container.clientWidth - getPriceAxisWidth();
    const plotH = container.clientHeight - 28;
    const col = d.color || "#f0b90b";
    const lw = (d.width || 2) + (isSelected ? 1 : 0);
    const dash = isDraft ? [5, 4] : dashArray(d.style || "solid");
    ctx.save();
    if (isSelected) {
      ctx.shadowColor = col;
      ctx.shadowBlur = 8;
    }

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
      ctx.font = "700 11.5px Inter, -apple-system, sans-serif";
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
      ctx.font = `700 ${11 + lw}px Inter, -apple-system, sans-serif`;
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
      [[x1, y1], [x2, y2]].forEach(([px, py]) => {
        ctx.beginPath();
        ctx.arc(px, py, 3.5, 0, Math.PI * 2);
        ctx.fill();
      });
    } else if (d.type === "fib") {
      const leftX = Math.min(x1, x2);
      const rightX = Math.max(x1, x2, leftX + 60);
      const diff = d.p2.price - d.p1.price;
      ctx.font = "600 11px Inter, -apple-system, sans-serif";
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
    } else if (d.type === "box" || d.type === "zoom") {
      const rx = Math.min(x1, x2);
      const ry = Math.min(y1, y2);
      const rw = Math.abs(x2 - x1);
      const rh = Math.abs(y2 - y1);
      const zCol = d.type === "zoom" ? "#f0b90b" : col;
      ctx.fillStyle = hexToRgba(zCol, d.type === "zoom" ? 0.18 : 0.14);
      ctx.strokeStyle = zCol;
      ctx.lineWidth = lw;
      ctx.setLineDash(d.type === "zoom" ? [5, 4] : dash);
      ctx.fillRect(rx, ry, rw, rh);
      ctx.strokeRect(rx, ry, rw, rh);
      if (d.type === "zoom") {
        ctx.setLineDash([]);
        ctx.font = "700 11px Inter, -apple-system, sans-serif";
        ctx.fillStyle = "#f0b90b";
        ctx.fillText("🔍 Zoom Area", rx + 6, ry + 15);
      }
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
      ctx.font = "700 11.5px Inter, -apple-system, sans-serif";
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
    badgeHitboxes = [];
    const w = container.clientWidth;
    const h = container.clientHeight;
    const plotW = Math.max(0, w - getPriceAxisWidth());
    const plotH = Math.max(0, h - 28);
    ctx.clearRect(0, 0, w, h);

    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 0, plotW, plotH);
    ctx.clip();

    // 1. Clean Outside-Candle Trade Badges + Connector Lines (hidden when a specific Position Box is focused)
    if (state.showTrades && !state.selectedTrade) {
      const range = chart.timeScale().getVisibleRange();
      const lr = chart.timeScale().getVisibleLogicalRange();
      const visibleBars = lr ? lr.to - lr.from : 200;
      const showLabels = visibleBars <= 360 && state.tf !== "1d";
      const bucket = tfSeconds(state.tf);

      if (range) {
        const candleByTime = new Map();
        for (const c of state.currentCandles) candleByTime.set(c.time, c);

        for (const tr of getChartTrades(state)) {
          if (!tr.entry) continue;
          const isOpen = tr.status === "OPEN" || !tr.close_time;
          const lastBar = state.currentCandles[state.currentCandles.length - 1];
          const anchorOpenTime = isOpen && lastBar ? Math.min(tr.open_time, lastBar.time) : tr.open_time;
          const anchorCloseTime = !isOpen && tr.close_time && lastBar ? Math.min(tr.close_time, lastBar.time) : tr.close_time;
          const tEnd = anchorCloseTime || anchorOpenTime;
          if (tEnd < range.from - 86400 || anchorOpenTime > range.to + 86400) continue;

          const x1 = timeToX(anchorOpenTime);
          const x2 = !isOpen && anchorCloseTime ? timeToX(anchorCloseTime) : null;
          if (x1 == null) continue;
          const x1Visible = x1 >= 0 && x1 <= plotW;
          const x2Visible = x2 != null && x2 >= 0 && x2 <= plotW;

          const isLong = isLongSide(tr.side);
          const win = (tr.pnl || 0) >= 0;
          const rInfo = humanReason(tr.exit_reason, tr.status);
          const entryCol = isOpen ? "#f0b90b" : (isLong ? "#0ecb81" : "#f6465d");
          const exitCol = rInfo.code === "PL" ? "#38bdf8" : (win ? "#0ecb81" : "#f6465d");

          const yEntryExact = priceToY(tr.entry);
          const yExitExact = !isOpen && tr.exit ? priceToY(tr.exit) : null;

          const cOpen = candleByTime.get(snapTime(anchorOpenTime, bucket));
          let anchorPrice = cOpen ? (isLong ? cOpen.low : cOpen.high) : tr.entry;
          if (isOpen && state.currentCandles.length) {
            const recent = state.currentCandles.slice(-5);
            anchorPrice = isLong
              ? Math.min(...recent.map((b) => b.low))
              : Math.max(...recent.map((b) => b.high));
          }
          const y1Base = priceToY(anchorPrice);
          if (y1Base == null) continue;
          const y1 = isLong ? y1Base + (isOpen ? 18 : 14) : y1Base - (isOpen ? 18 : 14);

          let y2 = null;
          if (x2 != null && tr.exit) {
            const cClose = candleByTime.get(snapTime(tr.close_time, bucket));
            const y2Base = priceToY(cClose ? (win ? cClose.high : cClose.low) : tr.exit);
            if (y2Base != null) y2 = win ? y2Base - 14 : y2Base + 14;
          }

          ctx.save();
          // Connecting dashed line from exact Entry dot -> exact Exit dot
          if (state.showLinks && x2 != null && yEntryExact != null && yExitExact != null && state.tf !== "1d") {
            ctx.strokeStyle = win ? "rgba(14, 203, 129, 0.42)" : "rgba(246, 70, 93, 0.42)";
            ctx.lineWidth = 1;
            ctx.setLineDash([4, 3]);
            ctx.beginPath();
            ctx.moveTo(x1, yEntryExact);
            ctx.lineTo(x2, yExitExact);
            ctx.stroke();
            ctx.setLineDash([]);
          }

          // Exact Entry dot on the candle + subtle stem to badge
          if (yEntryExact != null) {
            ctx.strokeStyle = hexToRgba(entryCol, 0.45);
            ctx.lineWidth = 1;
            ctx.beginPath();
            ctx.moveTo(x1, yEntryExact);
            ctx.lineTo(x1, y1);
            ctx.stroke();

            ctx.fillStyle = "#f0b90b";
            ctx.strokeStyle = "#0b0e11";
            ctx.lineWidth = 1.2;
            ctx.beginPath();
            ctx.arc(x1, yEntryExact, 3.1, 0, Math.PI * 2);
            ctx.fill();
            ctx.stroke();
          }

          // Exact Exit dot on the candle + subtle stem to badge
          if (x2 != null && yExitExact != null && y2 != null) {
            ctx.strokeStyle = hexToRgba(exitCol, 0.45);
            ctx.lineWidth = 1;
            ctx.beginPath();
            ctx.moveTo(x2, yExitExact);
            ctx.lineTo(x2, y2);
            ctx.stroke();

            ctx.fillStyle = exitCol;
            ctx.strokeStyle = "#0b0e11";
            ctx.lineWidth = 1.2;
            ctx.beginPath();
            ctx.arc(x2, yExitExact, 3.1, 0, Math.PI * 2);
            ctx.fill();
            ctx.stroke();
          }

          if (x1Visible) {
            if (showLabels || isOpen) {
              ctx.font = "700 10px Inter, -apple-system, sans-serif";
              const txt = isOpen
                ? `${isLong ? "▲" : "▼"} #${tr.seq} OPEN`
                : `${isLong ? "▲" : "▼"} #${tr.seq}`;
              const tw = ctx.measureText(txt).width + 12;
              const pillX = Math.max(4, Math.min(plotW - tw - 4, x1 - tw / 2));
              const pillY = isLong ? y1 : y1 - 17;
              ctx.fillStyle = "#12161d";
              ctx.strokeStyle = entryCol;
              ctx.lineWidth = isOpen ? 1.5 : 1.25;
              ctx.beginPath();
              ctx.roundRect(pillX, pillY, tw, 17, 4);
              ctx.fill();
              ctx.stroke();
              ctx.fillStyle = entryCol;
              ctx.textAlign = "center";
              ctx.fillText(txt, pillX + tw / 2, pillY + 12);
              badgeHitboxes.push({ x: pillX, y: pillY, w: tw, h: 17, trade: tr, kind: isOpen ? "OPEN" : "ENTRY" });
            } else {
              const sz = 4.5;
              ctx.fillStyle = entryCol;
              ctx.beginPath();
              if (isLong) {
                ctx.moveTo(x1, y1 - sz);
                ctx.lineTo(x1 - sz, y1 + sz * 0.75);
                ctx.lineTo(x1 + sz, y1 + sz * 0.75);
              } else {
                ctx.moveTo(x1, y1 + sz);
                ctx.lineTo(x1 - sz, y1 - sz * 0.75);
                ctx.lineTo(x1 + sz, y1 - sz * 0.75);
              }
              ctx.closePath();
              ctx.fill();
              badgeHitboxes.push({ x: x1 - 7, y: y1 - 7, w: 14, h: 14, trade: tr, kind: isOpen ? "OPEN" : "ENTRY" });
            }
          }

          if (x2Visible && y2 != null) {
            if (showLabels) {
              ctx.font = "700 10px Inter, -apple-system, sans-serif";
              const txt = rInfo.code;
              const tw = ctx.measureText(txt).width + 8;
              const bx = Math.max(4, Math.min(plotW - tw - 4, x2 - tw / 2));
              const by = y2 - 8;
              ctx.fillStyle = "#12161d";
              ctx.strokeStyle = exitCol;
              ctx.lineWidth = 1.3;
              ctx.beginPath();
              ctx.roundRect(bx, by, tw, 16, 4);
              ctx.fill();
              ctx.stroke();
              ctx.fillStyle = exitCol;
              ctx.textAlign = "center";
              ctx.fillText(txt, bx + tw / 2, y2 + 3.5);
              badgeHitboxes.push({ x: bx, y: by, w: tw, h: 16, trade: tr, kind: rInfo.code });
            } else {
              ctx.fillStyle = exitCol;
              ctx.beginPath();
              ctx.arc(x2, y2, 3.8, 0, Math.PI * 2);
              ctx.fill();
              badgeHitboxes.push({ x: x2 - 6, y: y2 - 6, w: 12, h: 12, trade: tr, kind: rInfo.code });
            }
          }
          ctx.restore();
        }
      }
    }

    // 2. Highlighted Position Box (Hover or Selected — works identically for OPEN and CLOSED trades!)
    if (state.hoveredTrade && (!state.selectedTrade || state.hoveredTrade.id !== state.selectedTrade.id)) {
      drawPositionBox(state.hoveredTrade, false);
    }
    if (state.selectedTrade) {
      drawPositionBox(state.selectedTrade, true);
    }

    // 3. User Drawings
    if (state.showDrawings) {
      state.drawings.forEach((d, idx) => drawUserShape(d, false, idx === state.selectedDrawingIdx));
      if (state.draft) drawUserShape(state.draft, true, false);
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
        ctx.font = "700 11.5px Inter, -apple-system, sans-serif";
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

  return { getPriceAxisWidth, timeToX, priceToY, pointToData, redrawOverlay, hitTestBadge };
}
