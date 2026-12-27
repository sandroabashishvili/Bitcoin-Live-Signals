import { DEFAULT_MARGINS, humanReason, isLongSide, snapTime, tfSeconds } from "./utils.js";

export function createInitialState() {
  const cfg = (typeof window !== "undefined" && window.__SSH_LIVE_CHART_CONFIG__) || {};
  return {
    market: cfg.market || "futures",
    dataBase: cfg.dataBase || "./data",
    tf: "15m",
    showTrades: true,
    showLinks: true,
    showVolume: false,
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
    // Unified filters (chart + table)
    filterSide: "ALL",
    filterOutcome: "ALL",
    filterSearch: "",
    filterSort: "newest",
    page: 1,
    pageSize: 5,
    // Vertical pan / manual price range (null = Auto-fit)
    manualPriceRange: null,
    marginTop: DEFAULT_MARGINS.top,
    marginBottom: DEFAULT_MARGINS.bottom,
    // Drawing tools & style
    tool: "cursor",
    drawColor: "#f0b90b",
    drawWidth: 2,
    drawStyle: "solid",
    showDrawings: true,
    drawings: [],
    selectedDrawingIdx: -1,
    draft: null,
    mousePos: null,
  };
}

export async function loadMarket(state, market, forceReload = false) {
  if (forceReload || !state.cache[market]) {
    const bust = forceReload ? `?t=${Date.now()}` : "";
    const base = state.dataBase || "./data";
    const [cRes, eRes] = await Promise.all([
      fetch(`${base}/candles_${market}.json${bust}`),
      fetch(`${base}/events_${market}.json${bust}`),
    ]);
    const candles = await cRes.json();
    const events = await eRes.json();
    const numbered = (events.trades || []).map((tr, idx) => ({ ...tr, seq: idx + 1 }));
    state.cache[market] = { candles, trades: numbered };
  }
  return state.cache[market];
}

export function matchesChartFilter(state, tr) {
  const long = isLongSide(tr.side);
  if (state.filterSide === "LONG" && !long) return false;
  if (state.filterSide === "SHORT" && long) return false;

  const r = String(tr.exit_reason || "").toLowerCase();
  if (state.filterOutcome === "TP" && !(r.includes("tp") || r.includes("take_profit"))) return false;
  if (state.filterOutcome === "SL" && !(r.includes("sl") || r.includes("stop_loss"))) return false;
  if (state.filterOutcome === "LOCK" && !r.includes("lock")) return false;
  return true;
}

export function getChartTrades(state) {
  return state.allTrades.filter((tr) => matchesChartFilter(state, tr));
}

export function rebuildTradeMap(state) {
  const bucket = tfSeconds(state.tf);
  state.tradeMapByTime = new Map();
  if (!state.currentCandles.length) return;
  const minT = state.currentCandles[0].time;
  const maxT = state.currentCandles[state.currentCandles.length - 1].time;
  const pushMap = (key, val) => {
    if (!state.tradeMapByTime.has(key)) state.tradeMapByTime.set(key, []);
    state.tradeMapByTime.get(key).push(val);
  };

  for (const tr of getChartTrades(state)) {
    const isOpen = tr.status === "OPEN" || !tr.close_time;
    const anchorOpen = isOpen ? Math.min(tr.open_time, maxT) : tr.open_time;
    const tOpen = snapTime(anchorOpen, bucket);
    if (tOpen >= minT && tOpen <= maxT && state.candleSet.has(tOpen)) {
      pushMap(tOpen, { kind: isOpen ? "OPEN" : "ENTRY", trade: tr });
    }
    if (tr.close_time) {
      const tClose = snapTime(tr.close_time, bucket);
      if (tClose >= minT && tClose <= maxT && state.candleSet.has(tClose)) {
        pushMap(tClose, { kind: humanReason(tr.exit_reason, tr.status).code, trade: tr });
      }
    }
  }
}
