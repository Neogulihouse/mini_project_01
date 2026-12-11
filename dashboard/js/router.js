// 해시 라우터: #/name?key=value
import { fmtHMS } from "./ui.js";

export const ROUTES = {
  dashboard: { title: "대시보드", load: () => import("./views/dashboard.js") },
  alerts: { title: "알림", load: () => import("./views/alerts.js") },
  cases: { title: "사건", load: () => import("./views/cases.js") },
  blocks: { title: "차단 관리", load: () => import("./views/blocks.js") },
  markets: { title: "종목 시세", load: () => import("./views/markets.js") },
  stats: { title: "통계", load: () => import("./views/stats.js") },
  infra: { title: "인프라 상태", load: () => import("./views/infra.js") },
  help: { title: "도움말", load: () => import("./views/help.js") },
  settings: { title: "설정", load: () => import("./views/settings.js") }
};
const APP_TITLE = "우상향 감시 대시보드";

export function parseHash() {
  const raw = location.hash.replace(/^#\/?/, "");
  const q = raw.indexOf("?");
  const name = (q < 0 ? raw : raw.slice(0, q)).replace(/\/+$/, "");
  return { name: ROUTES[name] ? name : "dashboard", params: new URLSearchParams(q < 0 ? "" : raw.slice(q + 1)) };
}
export function go(hash) { location.hash = hash; }

let current = null, token = 0, timer = null;

function setStatus(isMock) {
  const badge = document.getElementById("status-badge"), lu = document.getElementById("last-updated");
  badge.hidden = !isMock;
  lu.textContent = isMock ? "" : "마지막 갱신 " + fmtHMS(new Date().toISOString());
}

const REFRESH_MS = 1000;
let refreshBusy = false;

// 입력 중이거나 모달이 열려 있으면 주기 새로고침을 건너뛴다
function userIsEditing() {
  if (document.querySelector(".modal-back")) return true;
  const a = document.activeElement, view = document.getElementById("view");
  return !!(a && view && view.contains(a) && /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName));
}

function startPolling() {
  if (timer) clearInterval(timer);
  timer = setInterval(async () => {
    if (document.hidden || refreshBusy || userIsEditing() || !current || !current.inst || !current.inst.refresh) return;
    refreshBusy = true;
    try { await current.inst.refresh(); } catch (e) { console.error(e); } finally { refreshBusy = false; }
  }, REFRESH_MS);
}

async function render() {
  const { name, params } = parseHash();
  const my = ++token;
  const root = document.getElementById("view");
  if (current && current.name === name && current.inst && current.inst.onParams) { current.inst.onParams(params); return; }
  if (current && current.inst && current.inst.destroy) current.inst.destroy();
  current = null;
  while (root.firstChild) root.removeChild(root.firstChild);
  const r = ROUTES[name];
  document.getElementById("page-title").textContent = r.title;
  document.title = r.title + " · " + APP_TITLE;
  document.querySelectorAll(".nav-item[data-route]").forEach(a => {
    const on = a.dataset.route === name;
    a.classList.toggle("active", on);
    if (on) { a.setAttribute("aria-current", "page"); if (a.scrollIntoView) a.scrollIntoView({ inline: "nearest", block: "nearest" }); } else a.removeAttribute("aria-current");
  });
  setStatus(false);
  try {
    const mod = await r.load();
    if (my !== token) return;
    const ctx = { params, setStatus: v => { if (my === token) setStatus(v); }, go };
    const inst = (await mod.mount(root, ctx)) || {};
    if (my !== token) { if (inst.destroy) inst.destroy(); return; }
    current = { name, inst };
  } catch (e) {
    console.error(e);
    const p = document.createElement("p"); p.className = "empty"; p.textContent = "화면을 불러오지 못했어요. 새로고침해 주세요.";
    root.appendChild(p);
  }
}

export function startRouter() {
  window.addEventListener("hashchange", () => { render().then(() => { window.scrollTo(0, 0); }); });
  startPolling();
  return render();
}
