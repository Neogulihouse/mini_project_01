// 공통 유틸: DOM 헬퍼, 라벨/색 맵, 포맷, 아이콘, 토스트, 모달, 설정
export const NS = "http://www.w3.org/2000/svg";

export function el(tag, cls, text, attrs) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  if (attrs) for (const k in attrs) n.setAttribute(k, attrs[k]);
  return n;
}
export function svg(name, attrs, parent) {
  const n = document.createElementNS(NS, name);
  for (const k in attrs || {}) n.setAttribute(k, attrs[k]);
  if (parent) parent.appendChild(n);
  return n;
}
export function clear(n) { while (n.firstChild) n.removeChild(n.firstChild); }
export function append(parent, ...kids) { kids.forEach(k => { if (k) parent.appendChild(k); }); return parent; }

export const STAGE = { normal: "정상", caution: "주의", warning: "경고", danger: "위험", info: "정보" };
export const STATUS = { open: "미처리", checking: "확인 중", done: "조치 완료", false_positive: "오탐 종결" };
export const TYPE = { price_up: "시세 급등", price_down: "시세 급락", volume: "거래량 급증", block: "대량 거래 차단" };
export const STAGE_RANGE = { caution: "±8%", warning: "±15%", danger: "±20%" };
export const STAGE_COLOR = { caution: "#F59E0B", warning: "#F97316", danger: "#DC2626", volume: "#5B4CF5", info: "#8A91A8", normal: "#8A91A8" };
export const STAGE_RANK = { normal: 0, info: 1, caution: 2, warning: 3, danger: 4 };
export const MARKET_NAME = { "KRW-BTC": "비트코인", "KRW-ETH": "이더리움", "KRW-DOGE": "도지코인" };
export const MARKETS = ["KRW-BTC", "KRW-ETH", "KRW-DOGE"];

export function chip(kind, label) { return el("span", "chip " + kind, label); }

const ICONS = {
  bell: '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 8 3 8H3s3-1 3-8"/><path d="M10.3 21a1.9 1.9 0 0 0 3.4 0"/>',
  block: '<circle cx="12" cy="12" r="9"/><path d="M5.6 5.6l12.8 12.8"/>',
  flag: '<path d="M5 21V4M5 4h11l-2 4 2 4H5"/>',
  check: '<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.7 2.7L16 9.5"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  server: '<rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><path d="M7 7.5h.01M7 16.5h.01"/>',
  close: '<path d="M6 6l12 12M18 6L6 18"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  chevron: '<path d="M6 9l6 6 6-6"/>'
};
export function icon(name) {
  const s = svg("svg", { class: "ic", viewBox: "0 0 24 24", "aria-hidden": "true", focusable: "false" });
  const g = svg("g", {}, s);
  const tmp = new DOMParser().parseFromString('<svg xmlns="' + NS + '">' + ICONS[name] + "</svg>", "image/svg+xml");
  Array.from(tmp.documentElement.childNodes).forEach(c => g.appendChild(document.importNode(c, true)));
  return s;
}

// ---- 포맷 (KST) ----
const kstP = new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
function parts(iso) {
  const p = {};
  kstP.formatToParts(new Date(iso)).forEach(x => { p[x.type] = x.value; });
  if (p.hour === "24") p.hour = "00";
  return p;
}
export function fmtTime(iso) { const p = parts(iso); return p.month + "/" + p.day + " " + p.hour + ":" + p.minute; }
export function fmtTimeSec(iso) { const p = parts(iso); return p.month + "/" + p.day + " " + p.hour + ":" + p.minute + ":" + p.second; }
export function fmtHMS(iso) { const p = parts(iso); return p.hour + ":" + p.minute + ":" + p.second; }
export function fmtDate(d) { return d.slice(5).replace("-", "/"); }
export function won(n) { return Number(n).toLocaleString("ko-KR"); }
export function pct(rate, digits) {
  const v = rate * 100;
  return (v > 0 ? "+" : "") + v.toFixed(digits == null ? 2 : digits) + "%";
}
export function compact(n) {
  n = Number(n);
  const f = (v, d) => v.toLocaleString("ko-KR", { maximumFractionDigits: d });
  if (n >= 1e12) return f(n / 1e12, 2) + "조";
  if (n >= 1e8) return f(n / 1e8, 1) + "억";
  if (n >= 1e4) return f(n / 1e4, 1) + "만";
  return n.toLocaleString("ko-KR");
}
export function stageOfRate(r) {
  const a = Math.abs(r);
  return a >= 0.2 ? "danger" : a >= 0.15 ? "warning" : a >= 0.08 ? "caution" : "normal";
}
// 남은 시간: >=100h "100시간+", >=1h H:MM:SS, 그 외 MM:SS, <=0 "해제"
export function fmtRemain(sec) {
  if (sec <= 0) return "해제";
  if (sec >= 360000) return "100시간+";
  const h = Math.floor(sec / 3600), m = Math.floor(sec % 3600 / 60), s = sec % 60;
  const mm = String(m).padStart(2, "0"), ss = String(s).padStart(2, "0");
  return h >= 1 ? h + ":" + mm + ":" + ss : mm + ":" + ss;
}

// ---- 기준 시각 (mock 이면 가상 "지금") ----
export const MOCK_NOW = new Date("2026-12-10T17:39:30+09:00").getTime();
const loadedAt = Date.now();
export function nowMs(isMock) { return isMock ? MOCK_NOW + (Date.now() - loadedAt) : Date.now(); }

// ---- 설정 (localStorage, 실패해도 동작) ----
const KEY = "wsh.settings.v1";
const DEFAULTS = { sound: false, notify: false };
let mem = null;
export function getSettings() {
  if (mem) return Object.assign({}, mem);
  let s = {};
  try { s = JSON.parse(localStorage.getItem(KEY) || "{}") || {}; } catch (e) { s = {}; }
  mem = Object.assign({}, DEFAULTS, s);
  return Object.assign({}, mem);
}
export function saveSettings(s) {
  mem = Object.assign({}, DEFAULTS, s);
  let persisted = true;
  try { localStorage.setItem(KEY, JSON.stringify(mem)); } catch (e) { persisted = false; }
  window.dispatchEvent(new CustomEvent("settingschange"));
  return persisted;
}

// ---- 토스트 ----
export function toast(msg, kind) {
  let box = document.getElementById("toasts");
  if (!box) { box = el("div", "toasts", null, { "aria-live": "polite", id: "toasts" }); document.body.appendChild(box); }
  const t = el("div", "toast" + (kind ? " " + kind : ""), msg);
  box.appendChild(t);
  setTimeout(() => { t.classList.add("out"); setTimeout(() => t.remove(), 250); }, 3200);
}
export const MOCK_SAVE_MSG = "예시 모드: 서버에 저장되지 않았어요";

// ---- 모달 (confirm 대체). 반환: Promise<boolean> ----
export function confirmModal(title, message, okLabel, danger) {
  return new Promise(resolve => {
    const prev = document.activeElement;
    const back = el("div", "modal-back");
    const box = el("div", "modal", null, { role: "dialog", "aria-modal": "true", "aria-labelledby": "modal-title" });
    box.appendChild(el("h2", "modal-title", title, { id: "modal-title" }));
    box.appendChild(el("p", "modal-msg", message));
    const row = el("div", "modal-actions");
    const no = el("button", "btn", "취소", { type: "button" });
    const ok = el("button", "btn " + (danger ? "danger" : "primary"), okLabel || "확인", { type: "button" });
    row.appendChild(no); row.appendChild(ok); box.appendChild(row); back.appendChild(box);
    document.body.appendChild(back);
    function done(v) { document.removeEventListener("keydown", onKey); back.remove(); if (prev && prev.focus) prev.focus(); resolve(v); }
    function onKey(e) {
      if (e.key === "Escape") done(false);
      if (e.key === "Tab") {
        const f = [no, ok], i = f.indexOf(document.activeElement);
        e.preventDefault(); f[(i + (e.shiftKey ? -1 : 1) + 2) % 2].focus();
      }
    }
    document.addEventListener("keydown", onKey);
    no.addEventListener("click", () => done(false));
    ok.addEventListener("click", () => done(true));
    back.addEventListener("mousedown", e => { if (e.target === back) done(false); });
    ok.focus();
  });
}

// ---- 공통 컴포넌트 ----
export function card(title, sub) {
  const c = el("section", "card");
  if (title) {
    const h = el("h2", "card-title", title);
    if (sub) h.appendChild(el("span", "card-sub", sub));
    c.appendChild(h);
  }
  return c;
}
export function kpiCard(color, bg, ic, label, value, unit, deltaNode) {
  const c = el("article", "kpi");
  c.style.setProperty("--c", color); c.style.setProperty("--bg-c", bg);
  const i = el("span", "kpi-icon"); i.appendChild(icon(ic)); c.appendChild(i);
  c.appendChild(el("div", "kpi-label", label));
  const v = el("div", "kpi-value", String(value));
  if (unit) v.appendChild(el("small", null, unit));
  c.appendChild(v);
  if (deltaNode) c.appendChild(deltaNode);
  return c;
}
export function deltaNode(cls, strong, rest) {
  const d = el("div", "kpi-delta");
  if (strong) d.appendChild(el("b", cls, strong));
  d.appendChild(document.createTextNode((strong ? " " : "") + rest));
  return d;
}
// 표 생성: cols [{label, cls}], rows 는 호출 측에서 tbody 에 추가
export function table(cols, caption) {
  const wrap = el("div", "table-wrap");
  const t = el("table", "table");
  if (caption) t.appendChild(el("caption", "sr-only", caption));
  // 칸 너비(w)를 주면 고정 너비 표: 여러 표의 칸을 위아래로 맞출 때 쓴다
  if (cols.some(c => c.w)) {
    t.classList.add("fixed");
    const cg = el("colgroup");
    cols.forEach(c => cg.appendChild(el("col", null, null, c.w ? { style: "width:" + c.w } : null)));
    t.appendChild(cg);
  }
  const thead = el("thead"), tr = el("tr");
  cols.forEach(c => tr.appendChild(el("th", c.cls || null, c.label, { scope: "col" })));
  thead.appendChild(tr); t.appendChild(thead);
  const tbody = el("tbody"); t.appendChild(tbody);
  wrap.appendChild(t);
  return { wrap, tbody };
}
export function emptyRow(tbody, cols, msg) {
  const tr = el("tr"), td = el("td", "empty", msg);
  td.colSpan = cols; tr.appendChild(td); tbody.appendChild(tr);
}
export function td(text, cls) { return el("td", cls || null, text); }
export function tdNode(node, cls) { const c = el("td", cls || null); c.appendChild(node); return c; }
export function btn(label, cls, onClick, attrs) {
  const b = el("button", "btn " + (cls || ""), label, Object.assign({ type: "button" }, attrs || {}));
  if (onClick) b.addEventListener("click", onClick);
  return b;
}
export function segmented(options, value, onChange, label) {
  const g = el("div", "seg", null, { role: "group", "aria-label": label });
  options.forEach(o => {
    const b = el("button", "seg-btn" + (o.value === value ? " on" : ""), o.label, { type: "button", "aria-pressed": String(o.value === value) });
    b.addEventListener("click", () => {
      Array.from(g.children).forEach(x => { x.classList.remove("on"); x.setAttribute("aria-pressed", "false"); });
      b.classList.add("on"); b.setAttribute("aria-pressed", "true"); onChange(o.value);
    });
    g.appendChild(b);
  });
  return g;
}
export function field(labelText, control, id) {
  const w = el("label", "field");
  w.appendChild(el("span", "field-label", labelText));
  w.appendChild(control);
  return w;
}
export function select(options, value, onChange, ariaLabel) {
  const s = el("select", "input", null, { "aria-label": ariaLabel });
  options.forEach(o => { const op = el("option", null, o.label, { value: o.value }); if (o.value === value) op.selected = true; s.appendChild(op); });
  s.addEventListener("change", () => onChange(s.value));
  return s;
}
export function loading() { return el("p", "empty", "불러오는 중…"); }
