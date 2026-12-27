import { FIB_LEVELS, distToSegment, fmtNum } from "./utils.js";

export function createDrawings({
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
}) {
  const { getPriceAxisWidth, timeToX, priceToY, pointToData, redrawOverlay } = overlayApi;

  function hideContextMenu() {
    ctxMenu.style.display = "none";
  }

  function syncStyleBarUI() {
    document.querySelectorAll("#ds-colors .swatch").forEach((s) => {
      s.classList.toggle("active", s.dataset.color === state.drawColor);
    });
    document.querySelectorAll("#ds-widths .btn").forEach((b) => {
      b.classList.toggle("active", Number(b.dataset.width) === state.drawWidth);
    });
    document.querySelectorAll("#ds-styles .btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.style === state.drawStyle);
    });
  }

  function hitTestDrawing(x, y) {
    if (!state.showDrawings || !state.drawings.length) return -1;
    const plotW = container.clientWidth - getPriceAxisWidth();
    const TOL = 9;

    for (let i = state.drawings.length - 1; i >= 0; i--) {
      const d = state.drawings[i];
      if (d.type === "hline") {
        const ly = priceToY(d.p1.price);
        if (ly != null && Math.abs(y - ly) <= TOL) return i;
      } else if (d.type === "vline") {
        const lx = timeToX(d.p1.time);
        if (lx != null && Math.abs(x - lx) <= TOL) return i;
      } else if (d.type === "text") {
        const tx = timeToX(d.p1.time);
        const ty = priceToY(d.p1.price);
        if (tx != null && ty != null && x >= tx - 4 && x <= tx + 150 && y >= ty - 16 && y <= ty + 14) return i;
      } else if (d.p1 && d.p2) {
        const x1 = timeToX(d.p1.time);
        const y1 = priceToY(d.p1.price);
        const x2 = timeToX(d.p2.time);
        const y2 = priceToY(d.p2.price);
        if (x1 == null || y1 == null || x2 == null || y2 == null) continue;

        if (d.type === "trend") {
          if (distToSegment(x, y, x1, y1, x2, y2) <= TOL) return i;
        } else if (d.type === "ray") {
          let ex = x2;
          let ey = y2;
          if (Math.abs(x2 - x1) > 1) {
            const slope = (y2 - y1) / (x2 - x1);
            ex = x2 >= x1 ? plotW : 0;
            ey = y1 + slope * (ex - x1);
          }
          if (distToSegment(x, y, x1, y1, ex, ey) <= TOL) return i;
        } else if (d.type === "box" || d.type === "ruler") {
          const minX = Math.min(x1, x2) - 4;
          const maxX = Math.max(x1, x2) + 4;
          const minY = Math.min(y1, y2) - 4;
          const maxY = Math.max(y1, y2) + 4;
          if (x >= minX && x <= maxX && y >= minY && y <= maxY) return i;
        } else if (d.type === "fib") {
          const leftX = Math.min(x1, x2);
          const rightX = Math.max(x1, x2, leftX + 60);
          if (x >= leftX - 4 && x <= rightX + 4) {
            const diff = d.p2.price - d.p1.price;
            for (const { r } of FIB_LEVELS) {
              const fy = priceToY(d.p2.price - diff * r);
              if (fy != null && Math.abs(y - fy) <= TOL) return i;
            }
          }
        }
      }
    }
    return -1;
  }

  function selectDrawing(idx) {
    state.selectedDrawingIdx = idx;
    if (idx >= 0 && state.drawings[idx]) {
      const d = state.drawings[idx];
      state.drawColor = d.color || "#f0b90b";
      state.drawWidth = d.width || 2;
      state.drawStyle = d.style || "solid";
      syncStyleBarUI();
      dsToolName.textContent = "Selected";
      dsDeleteBtn.style.display = "inline-block";
      styleBar.style.display = "flex";
    } else if (state.tool === "cursor") {
      dsDeleteBtn.style.display = "none";
      styleBar.style.display = "none";
    }
    redrawOverlay();
  }

  function deleteSelectedDrawing() {
    if (state.selectedDrawingIdx >= 0 && state.selectedDrawingIdx < state.drawings.length) {
      state.drawings.splice(state.selectedDrawingIdx, 1);
      selectDrawing(-1);
    }
  }

  function setTool(tool) {
    hideContextMenu();
    state.tool = tool;
    state.draft = null;
    state.mousePos = null;
    if (tool !== "cursor") state.selectedDrawingIdx = -1;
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
      zoom: "🔍 Zoom Box",
      text: "Text Note",
    };
    if (names[tool]) {
      dsToolName.textContent = names[tool];
      dsDeleteBtn.style.display = "none";
      styleBar.style.display = "flex";
      tooltipEl.style.display = "none";
    } else if (state.selectedDrawingIdx < 0) {
      dsDeleteBtn.style.display = "none";
      styleBar.style.display = "none";
    }
    redrawOverlay();
  }

  function showContextMenu(clientX, clientY) {
    const rect = container.getBoundingClientRect();
    const x = clientX - rect.left;
    const y = clientY - rect.top;
    const pt = pointToData(x, y);
    const hitIdx = hitTestDrawing(x, y);
    if (hitIdx >= 0) selectDrawing(hitIdx);

    const items = [];
    if (hitIdx >= 0) {
      items.push(`<button class="ctx-item danger" data-act="del-one"><span>🗑 Delete This Drawing</span></button>`);
      items.push(`<div class="ctx-sep"></div>`);
    }
    if (state.selectedTrade) {
      items.push(`<button class="ctx-item" data-act="clear-pos"><span>✕ Clear Highlighted Position (#${state.selectedTrade.seq})</span></button>`);
      items.push(`<div class="ctx-sep"></div>`);
    }
    if (pt) {
      items.push(`<button class="ctx-item" data-act="add-hline"><span>➕ Horizontal Line at $${fmtNum(pt.price)}</span></button>`);
      items.push(`<button class="ctx-item" data-act="add-text"><span>📝 Add Text Note Here</span></button>`);
      items.push(`<div class="ctx-sep"></div>`);
    }
    items.push(`<button class="ctx-item" data-act="reset-view"><span>⟲ Reset Chart View (Auto)</span></button>`);
    items.push(`<button class="ctx-item" data-act="shot"><span>📷 Save Chart Screenshot</span></button>`);
    if (state.drawings.length) {
      items.push(`<div class="ctx-sep"></div>`);
      items.push(`<button class="ctx-item danger" data-act="clear-all"><span>🗑 Clear All Drawings (${state.drawings.length})</span></button>`);
    }

    ctxMenu.innerHTML = items.join("");
    ctxMenu.style.display = "block";
    const mw = ctxMenu.offsetWidth || 220;
    const mh = ctxMenu.offsetHeight || 160;
    ctxMenu.style.left = `${Math.min(rect.width - mw - 8, Math.max(8, x))}px`;
    ctxMenu.style.top = `${Math.min(rect.height - mh - 8, Math.max(8, y))}px`;

    ctxMenu.querySelectorAll(".ctx-item").forEach((btn) => {
      btn.addEventListener("click", () => {
        const act = btn.dataset.act;
        hideContextMenu();
        if (act === "del-one") {
          deleteSelectedDrawing();
        } else if (act === "clear-pos") {
          clearTradeLines();
        } else if (act === "add-hline" && pt) {
          state.drawings.push({ type: "hline", p1: pt, color: state.drawColor, width: state.drawWidth, style: state.drawStyle });
          selectDrawing(state.drawings.length - 1);
        } else if (act === "add-text" && pt) {
          const txt = window.prompt("Chart note text:");
          if (txt && txt.trim()) {
            state.drawings.push({ type: "text", p1: pt, text: txt.trim(), color: state.drawColor, width: state.drawWidth, style: state.drawStyle });
            selectDrawing(state.drawings.length - 1);
          }
        } else if (act === "reset-view") {
          panZoomApi.setAutoScale(true);
          panZoomApi.applyViewRange();
        } else if (act === "shot") {
          document.getElementById("btn-shot").click();
        } else if (act === "clear-all") {
          state.drawings = [];
          selectDrawing(-1);
        }
      });
    });
  }

  // Event wiring for drawing rail, overlay canvas, keyboard, style bar
  const onContext = (e) => {
    e.preventDefault();
    if (state.tool !== "cursor") setTool("cursor");
    else showContextMenu(e.clientX, e.clientY);
  };
  container.addEventListener("contextmenu", onContext);
  overlay.addEventListener("contextmenu", onContext);
  document.addEventListener("click", (e) => {
    if (!ctxMenu.contains(e.target)) hideContextMenu();
  });

  overlay.addEventListener("click", (e) => {
    if (state.tool === "cursor") return;
    const rect = overlay.getBoundingClientRect();
    const pt = pointToData(e.clientX - rect.left, e.clientY - rect.top);
    if (!pt) return;
    const styleProps = { color: state.drawColor, width: state.drawWidth, style: state.drawStyle };

    if (state.tool === "hline" || state.tool === "vline") {
      state.drawings.push({ type: state.tool, p1: pt, ...styleProps });
      setTool("cursor");
      selectDrawing(state.drawings.length - 1);
      return;
    }

    if (state.tool === "text") {
      const txt = window.prompt("Chart note text:");
      if (txt && txt.trim()) {
        state.drawings.push({ type: "text", p1: pt, text: txt.trim(), ...styleProps });
        setTool("cursor");
        selectDrawing(state.drawings.length - 1);
      } else {
        setTool("cursor");
      }
      return;
    }

    if (!state.draft) {
      state.draft = { type: state.tool, p1: pt, p2: pt, ...styleProps };
    } else {
      if (state.tool === "zoom") {
        const from = Math.min(state.draft.p1.time, pt.time);
        const to = Math.max(state.draft.p1.time, pt.time);
        state.draft = null;
        setTool("cursor");
        if (to > from) {
          chart.timeScale().setVisibleRange({ from, to });
          requestAnimationFrame(redrawOverlay);
        }
        return;
      }
      state.drawings.push({ ...state.draft, p2: pt, ...styleProps });
      state.draft = null;
      setTool("cursor");
      selectDrawing(state.drawings.length - 1);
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
    const tag = (e.target && e.target.tagName) || "";
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
    if (e.key === "Escape") {
      hideContextMenu();
      if (state.tool !== "cursor") setTool("cursor");
      else if (state.selectedDrawingIdx >= 0) selectDrawing(-1);
      else if (state.selectedTrade) clearTradeLines();
    } else if ((e.key === "Delete" || e.key === "Backspace") && state.selectedDrawingIdx >= 0) {
      e.preventDefault();
      deleteSelectedDrawing();
    } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && state.drawings.length) {
      state.drawings.pop();
      selectDrawing(-1);
    }
  });

  document.querySelectorAll("#draw-rail .rail-btn[data-tool]").forEach((b) => {
    b.addEventListener("click", () => setTool(b.dataset.tool));
  });

  document.getElementById("btn-undo-drawing").addEventListener("click", () => {
    state.drawings.pop();
    selectDrawing(-1);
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
    selectDrawing(-1);
  });

  document.querySelectorAll("#ds-colors .swatch").forEach((s) => {
    s.addEventListener("click", () => {
      state.drawColor = s.dataset.color;
      syncStyleBarUI();
      if (state.draft) state.draft.color = state.drawColor;
      if (state.selectedDrawingIdx >= 0 && state.drawings[state.selectedDrawingIdx]) {
        state.drawings[state.selectedDrawingIdx].color = state.drawColor;
      }
      redrawOverlay();
    });
  });

  document.querySelectorAll("#ds-widths .btn").forEach((b) => {
    b.addEventListener("click", () => {
      state.drawWidth = Number(b.dataset.width);
      syncStyleBarUI();
      if (state.draft) state.draft.width = state.drawWidth;
      if (state.selectedDrawingIdx >= 0 && state.drawings[state.selectedDrawingIdx]) {
        state.drawings[state.selectedDrawingIdx].width = state.drawWidth;
      }
      redrawOverlay();
    });
  });

  document.querySelectorAll("#ds-styles .btn").forEach((b) => {
    b.addEventListener("click", () => {
      state.drawStyle = b.dataset.style;
      syncStyleBarUI();
      if (state.draft) state.draft.style = state.drawStyle;
      if (state.selectedDrawingIdx >= 0 && state.drawings[state.selectedDrawingIdx]) {
        state.drawings[state.selectedDrawingIdx].style = state.drawStyle;
      }
      redrawOverlay();
    });
  });

  dsDeleteBtn.addEventListener("click", deleteSelectedDrawing);

  return { hitTestDrawing, selectDrawing, hideContextMenu };
}
