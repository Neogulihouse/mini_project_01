// 모든 종류의 알림(급등락·거래량·차단): 사이드바 배지, 종 아이콘 점/패널, 새 알림 토스트
import { getJSON } from "./api.js";
import { el, clear, fmtHMS, toast, MARKET_NAME, TYPE, STAGE } from "./ui.js";

const KEY = "lastSeenAlertId";
const POLL_MS = 1000;
const MAX_TOASTS = 3;

let items = [];          // 최신순 [{id, a}]
let maxId = 0;
let prevMax = null;      // null = 첫 조회 전
let memSeen = 0;         // localStorage 실패 시 대체
let started = false;

let badge, bell, dot, panel;

function idOf(a) { return parseInt(String(a.alert_id).split("-")[1], 10) || 0; }

function readSeen() {
  let v = memSeen;
  try {
    const s = localStorage.getItem(KEY);
    if (s != null) v = Number(s) || 0;
  } catch (e) { /* 메모리 값 사용 */ }
  return v;
}
function writeSeen(v) {
  memSeen = v;
  try { localStorage.setItem(KEY, String(v)); } catch (e) { /* 메모리만 */ }
}
function lastSeen() {
  const s = readSeen();
  return s > maxId ? 0 : s; // DB 초기화로 id 가 다시 시작된 경우
}
function unreadCount() {
  const s = lastSeen();
  return items.filter(x => x.id > s).length;
}

function msgOf(a) {
  if (a.type === "block") return a.user + "의 거래가 차단되었습니다.";
  const name = MARKET_NAME[a.market] || a.market;
  if (a.type === "volume") return name + " 거래량 급증 " + a.value;
  return name + " " + (TYPE[a.type] || a.type) + " " + (STAGE[a.stage] || a.stage) + " " + a.value;
}

function hm(iso) { return fmtHMS(iso).slice(0, 5); }

function updateBadges() {
  const n = unreadCount();
  badge.hidden = n === 0;
  badge.textContent = String(n);
  badge.setAttribute("aria-label", "새 알림 " + n + "건");
  dot.hidden = n === 0;
  bell.setAttribute("aria-label", n > 0 ? "알림 " + n + "건" : "알림");
}

function renderPanel() {
  clear(panel);
  const s = lastSeen();
  if (!items.length) {
    panel.appendChild(el("p", "bell-empty", "새 알림이 없어요"));
  } else {
    const ul = el("ul", "bell-list", null, { "aria-label": "알림" });
    items.forEach(x => {
      const li = el("li", "bell-item" + (x.id > s ? " unread" : ""));
      li.appendChild(el("div", "bell-msg", msgOf(x.a)));
      li.appendChild(el("div", "bell-meta", x.a.market + " · " + hm(x.a.created_at)));
      ul.appendChild(li);
    });
    panel.appendChild(ul);
  }
  const foot = el("a", "bell-foot", "알림 전체 보기", { href: "#/alerts" });
  foot.addEventListener("click", closePanel);
  panel.appendChild(foot);
}

function isOpen() { return !panel.hidden; }
function openPanel() {
  renderPanel();          // 읽음 처리 전에 그려서 안 읽은 알림이 강조돼요
  panel.hidden = false;
  bell.setAttribute("aria-expanded", "true");
  markAllRead();
}
function closePanel() {
  panel.hidden = true;
  bell.setAttribute("aria-expanded", "false");
}

export function markAllRead() {
  if (maxId > 0) writeSeen(maxId);
  if (badge) updateBadges();
}

let pollBusy = false;
async function poll() {
  if (pollBusy) return;
  pollBusy = true;
  try { await pollOnce(); } finally { pollBusy = false; }
}
async function pollOnce() {
  if (document.hidden) return;
  const r = await getJSON("/api/alerts?limit=10", () => []);
  if (r.source === "mock" || !Array.isArray(r.data)) return; // 실패하면 이전 상태 유지
  const list = r.data.map(a => ({ id: idOf(a), a })).filter(x => x.id > 0);
  list.sort((x, y) => y.id - x.id);
  const newMax = list.length ? list[0].id : 0;

  if (prevMax !== null && newMax < prevMax) prevMax = newMax; // DB 초기화: 토스트 없이 기준만 재설정
  const fresh = prevMax === null ? [] : list.filter(x => x.id > prevMax).reverse().slice(0, MAX_TOASTS);
  prevMax = newMax;

  items = list;
  maxId = newMax;
  fresh.forEach(x => (x.a.type === "block" || x.a.stage === "danger") ? toast(msgOf(x.a), "warn") : toast(msgOf(x.a)));

  if (isOpen()) { markAllRead(); renderPanel(); } // 패널이 열려 있으면 바로 읽음
  updateBadges();
  if (location.hash.startsWith("#/alerts")) markAllRead();
}

export function startNotify() {
  if (started) return;
  started = true;
  badge = document.getElementById("nav-alert-badge");
  bell = document.getElementById("btn-bell");
  dot = document.getElementById("bell-dot");
  panel = document.getElementById("bell-panel");
  if (!badge || !bell || !dot || !panel) return;

  bell.addEventListener("click", () => { isOpen() ? closePanel() : openPanel(); });
  document.addEventListener("mousedown", e => {
    if (isOpen() && !panel.contains(e.target) && !bell.contains(e.target)) closePanel();
  });
  document.addEventListener("keydown", e => {
    if (e.key === "Escape" && isOpen()) { closePanel(); bell.focus(); }
  });
  window.addEventListener("hashchange", () => {
    if (location.hash.startsWith("#/alerts")) markAllRead();
  });

  updateBadges();
  poll();
  setInterval(poll, POLL_MS);
}
