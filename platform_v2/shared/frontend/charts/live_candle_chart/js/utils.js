export const FIB_LEVELS = [
  { r: 0, color: "#848e9c" },
  { r: 0.236, color: "#f6465d" },
  { r: 0.382, color: "#f0b90b" },
  { r: 0.5, color: "#0ecb81" },
  { r: 0.618, color: "#38bdf8" },
  { r: 0.786, color: "#c084fc" },
  { r: 1, color: "#848e9c" },
];

export const DEFAULT_MARGINS = { top: 0.08, bottom: 0.12 };

export const fmtNum = (n) =>
  n == null || Number.isNaN(n)
    ? "—"
    : Number(n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export const fmtPnl = (n) => {
  if (n == null || Number.isNaN(n)) return "—";
  const num = Number(n);
  return `${num >= 0 ? "+" : "-"}$${fmtNum(Math.abs(num))}`;
};

export const fmtUtc = (sec) => (!sec ? "—" : new Date(sec * 1000).toISOString().slice(0, 16).replace("T", " "));
export const fmtShortTime = (sec) => (!sec ? "—" : new Date(sec * 1000).toISOString().slice(5, 16).replace("T", " "));
export const tfSeconds = (tf) => ({ "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400 }[tf] || 900);
export const snapTime = (ts, bucket) => Math.floor(ts / bucket) * bucket;
export const isLongSide = (side) => side === "BUY" || side === "LONG";

export function dashArray(style) {
  if (style === "dashed") return [8, 5];
  if (style === "dotted") return [2, 4];
  return [];
}

export function hexToRgba(hex, alpha) {
  const h = hex.replace("#", "");
  const r = parseInt(h.slice(0, 2), 16) || 240;
  const g = parseInt(h.slice(2, 4), 16) || 185;
  const b = parseInt(h.slice(4, 6), 16) || 11;
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

export function fmtDur(openSec, closeSec) {
  if (!openSec || !closeSec) return "open";
  const mins = Math.max(1, Math.round((closeSec - openSec) / 60));
  if (mins < 60) return `${mins}m`;
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  return h < 24 ? `${h}h ${m}m` : `${Math.floor(h / 24)}d ${h % 24}h`;
}

export function humanReason(reason, status) {
  if (status === "OPEN") return { label: "OPEN", cls: "pill-open", code: "OP" };
  const r = String(reason || status || "").toLowerCase();
  if (r.includes("tp") || r.includes("take_profit")) return { label: "Take Profit", cls: "pill-tp", code: "TP" };
  if (r.includes("sl") || r.includes("stop_loss")) return { label: "Stop Loss", cls: "pill-sl", code: "SL" };
  if (r.includes("lock")) return { label: "Profit Lock", cls: "pill-lock", code: "PL" };
  if (r.includes("force")) return { label: "Force Close", cls: "pill-open", code: "FC" };
  return { label: reason || status || "Closed", cls: "pill-open", code: "EX" };
}

export function calcEma(cData, period) {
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

export function distToSegment(px, py, x1, y1, x2, y2) {
  const dx = x2 - x1;
  const dy = y2 - y1;
  const len2 = dx * dx + dy * dy;
  if (len2 < 1) return Math.hypot(px - x1, py - y1);
  const t = Math.max(0, Math.min(1, ((px - x1) * dx + (py - y1) * dy) / len2));
  return Math.hypot(px - (x1 + t * dx), py - (y1 + t * dy));
}
