import { fmtDur, fmtNum, fmtPnl, fmtShortTime, fmtUtc, humanReason, isLongSide } from "./utils.js";
import { getChartTrades } from "./state.js";

export function createTradesTable({ state, selectTrade }) {
  const tradesCard = document.getElementById("trades-card");
  const toggleTableBtn = document.getElementById("btn-toggle-table");
  const tbody = document.getElementById("trades-tbody");
  const tradesTitle = document.getElementById("trades-title");
  const kpiStrip = document.getElementById("kpi-strip");
  const pagerInfo = document.getElementById("pager-info");
  const prevBtn = document.getElementById("page-prev");
  const nextBtn = document.getElementById("page-next");
  const pageSizeSelect = document.getElementById("page-size-select");

  function getFilteredTrades() {
    const q = state.filterSearch.trim().toLowerCase();
    const isIdQuery = /^#?\d{1,3}$/.test(q);
    const idDigits = q.replace(/^#/, "");
    const list = getChartTrades(state).filter((tr) => {
      if (!q) return true;
      if (isIdQuery) {
        return String(tr.seq) === idDigits || String(tr.seq).startsWith(idDigits);
      }
      const rInfo = humanReason(tr.exit_reason, tr.status);
      const hay = `#${tr.seq} ${tr.side} ${fmtUtc(tr.open_time)} ${tr.entry} ${tr.exit} ${rInfo.label} ${tr.exit_reason || ""}`.toLowerCase();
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
      <span class="kpi-chip">Net PnL<strong class="${netPnl >= 0 ? "up" : "down"}">${fmtPnl(netPnl)}</strong></span>
    `;

    const pages = Math.max(1, Math.ceil(total / state.pageSize));
    state.page = Math.min(Math.max(1, state.page), pages);
    const start = (state.page - 1) * state.pageSize;
    const slice = filtered.slice(start, start + state.pageSize);

    tbody.innerHTML = slice.length
      ? slice.map((tr) => {
          const isLong = isLongSide(tr.side);
          const isOpen = tr.status === "OPEN" || !tr.close_time;
          const pnlCls = tr.pnl > 0 ? "up" : tr.pnl < 0 ? "down" : "";
          const rInfo = humanReason(tr.exit_reason, tr.status);
          const selCls = state.selectedTrade && state.selectedTrade.id === tr.id ? "selected" : "";
          const lastBar = state.currentCandles[state.currentCandles.length - 1];
          const closeCol = isOpen
            ? `<strong style="color:var(--cw-gold);">OPEN</strong><span class="sub-val">${fmtDur(tr.open_time, Math.max(tr.open_time, lastBar?.time || tr.open_time))}</span>`
            : `${fmtShortTime(tr.close_time)}<span class="sub-val">${fmtDur(tr.open_time, tr.close_time)}</span>`;
          const exitCol = isOpen
            ? `<strong style="color:var(--cw-gold);">$${fmtNum(lastBar?.close ?? tr.entry)}</strong>`
            : `<strong>${tr.exit ? "$" + fmtNum(tr.exit) : "—"}</strong>`;
          return `
            <tr data-id="${tr.id}" class="${selCls}">
              <td><strong>#${tr.seq}</strong></td>
              <td><span class="pill ${isLong ? "pill-long" : "pill-short"}">${tr.side}</span></td>
              <td>${fmtShortTime(tr.open_time)} → ${closeCol}</td>
              <td>$${fmtNum(tr.entry)} → ${exitCol}</td>
              <td><span class="up">${tr.tp ? "$" + fmtNum(tr.tp) : "—"}</span> / <span class="down">${tr.sl ? "$" + fmtNum(tr.sl) : "—"}</span></td>
              <td><span class="pill ${rInfo.cls}">${isOpen ? "OPEN" : rInfo.label}</span></td>
              <td class="${pnlCls}"><strong>${fmtPnl(tr.pnl)}</strong></td>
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

  toggleTableBtn.addEventListener("click", () => {
    const collapsed = tradesCard.classList.toggle("collapsed");
    toggleTableBtn.textContent = collapsed ? "▾ Show Table" : "▴ Hide";
  });

  return { renderTable, tbody };
}
