import { getJSON, mutate } from "../api.js";
import { buildAlerts } from "../mock-extra.js";
import { nowMs, el, clear, append, chip, fmtTime, won, pct, STAGE, STATUS, TYPE, MARKET_NAME, MARKETS, MOCK_SAVE_MSG, toast, card, table, emptyRow, td, tdNode, btn, select, loading, STAGE_COLOR } from "../ui.js";

const PAGE = 10;
const overrides = {}; // 서버 저장이 안 된 로컬 변경 (세션 동안 유지)
const ME = "진성현";

function applyOverride(a) {
  const o = overrides[a.alert_id];
  if (!o) return a;
  return Object.assign({}, a, o, { history: (a.history || []).concat(o.extraHistory || []) });
}

export async function mount(root, ctx) {
  const state = { all: [], market: "", stage: "", type: "", status: "", q: ctx.params.get("q") || "", page: 1, openId: ctx.params.get("id") || null, mock: false };
  let alive = true;

  // ---- 필터 바 ----
  const bar = el("div", "filters");
  const opt = (map, firstLabel) => [{ value: "", label: firstLabel }].concat(Object.keys(map).map(k => ({ value: k, label: map[k] })));
  const sMarket = select([{ value: "", label: "종목: 전체" }].concat(MARKETS.map(m => ({ value: m, label: m.replace("KRW-", "") }))), "", v => { state.market = v; state.page = 1; draw(); }, "종목 필터");
  const stageLabels = { caution: "주의", warning: "경고", danger: "위험", info: "정보" };
  const sStage = select(opt(stageLabels, "단계: 전체"), "", v => { state.stage = v; state.page = 1; draw(); }, "단계 필터");
  const sType = select(opt(TYPE, "유형: 전체"), "", v => { state.type = v; state.page = 1; draw(); }, "유형 필터");
  const sStatus = select(opt(STATUS, "상태: 전체"), "", v => { state.status = v; state.page = 1; draw(); }, "상태 필터");
  const search = el("input", "input", null, { type: "search", placeholder: "알림 ID · 종목 검색", "aria-label": "알림 ID 또는 종목 검색" });
  search.value = state.q;
  search.addEventListener("input", () => { state.q = search.value.trim(); state.page = 1; draw(); });
  append(bar, sMarket, sStage, sType, sStatus, search);

  const chips = el("div", "chip-row", null, { "aria-label": "상태별 건수" });
  const c = card();
  const t = table([{ label: "알림 ID" }, { label: "종목" }, { label: "유형" }, { label: "단계" }, { label: "값", cls: "num" }, { label: "상태" }, { label: "발생 시각" }], "알림 목록");
  const pager = el("div", "pager");
  const count = el("p", "result-count", "", { "aria-live": "polite" });
  append(c, count, t.wrap, pager);
  const drawerHost = el("div");
  append(root, bar, chips, c, drawerHost);
  t.tbody.appendChild(el("tr")).appendChild(loading());

  function filtered() {
    const q = state.q.toLowerCase();
    return state.all.filter(a =>
      (!state.market || a.market === state.market) && (!state.stage || a.stage === state.stage) &&
      (!state.type || a.type === state.type) && (!state.status || a.status === state.status) &&
      (!q || a.alert_id.toLowerCase().includes(q) || a.market.toLowerCase().includes(q) || (MARKET_NAME[a.market] || "").includes(q)));
  }

  function drawChips() {
    clear(chips);
    const n = k => state.all.filter(a => a.status === k).length;
    [["open", "미처리"], ["checking", "확인 중"], ["done", "조치 완료"], ["false_positive", "오탐 종결"]].forEach(([k, l]) => {
      const b = el("button", "sum-chip " + k + (state.status === k ? " on" : ""), null, { type: "button", "aria-pressed": String(state.status === k) });
      b.appendChild(el("span", "sum-label", l));
      b.appendChild(el("b", null, String(n(k))));
      b.addEventListener("click", () => { state.status = state.status === k ? "" : k; sStatus.value = state.status; state.page = 1; draw(); });
      chips.appendChild(b);
    });
    chips.appendChild(el("span", "chip-total", "전체 " + state.all.length + "건"));
  }

  function draw() {
    drawChips();
    const list = filtered();
    const pages = Math.max(1, Math.ceil(list.length / PAGE));
    if (state.page > pages) state.page = pages;
    const slice = list.slice((state.page - 1) * PAGE, state.page * PAGE);
    count.textContent = "조건에 맞는 알림 " + list.length + "건";
    clear(t.tbody);
    if (!slice.length) emptyRow(t.tbody, 7, "조건에 맞는 알림이 없어요. 필터를 바꿔 보세요.");
    slice.forEach(a => {
      const tr = el("tr", "row-link" + (a.alert_id === state.openId ? " sel" : ""));
      const idc = el("td", "id"); idc.appendChild(el("a", null, a.alert_id, { href: "#/alerts?id=" + a.alert_id }));
      tr.appendChild(idc);
      tr.appendChild(td(a.market));
      tr.appendChild(td(TYPE[a.type] || a.type));
      tr.appendChild(tdNode(chip(a.stage, STAGE[a.stage] || a.stage)));
      tr.appendChild(td(a.value, "num"));
      tr.appendChild(tdNode(chip(a.status, STATUS[a.status] || a.status)));
      tr.appendChild(td(fmtTime(a.created_at)));
      tr.addEventListener("click", e => { if (e.target.tagName !== "A") ctx.go("#/alerts?id=" + a.alert_id); });
      t.tbody.appendChild(tr);
    });
    clear(pager);
    if (pages > 1) {
      const go = p => { state.page = p; draw(); };
      const prev = btn("이전", "sm", () => go(state.page - 1), { "aria-label": "이전 페이지" }); prev.disabled = state.page <= 1;
      const next = btn("다음", "sm", () => go(state.page + 1), { "aria-label": "다음 페이지" }); next.disabled = state.page >= pages;
      pager.appendChild(prev);
      for (let p = 1; p <= pages; p++) {
        const b = btn(String(p), "sm page" + (p === state.page ? " on" : ""), () => go(p), { "aria-label": p + "페이지" });
        if (p === state.page) b.setAttribute("aria-current", "page");
        pager.appendChild(b);
      }
      pager.appendChild(next);
    }
    drawDrawer();
  }

  // ---- 상세 드로어 ----
  let lastFocus = null;
  function closeDrawer() { ctx.go("#/alerts"); }
  let polling = false;
  function drawDrawer() {
    // 주기 새로고침 중이고 메모에 저장 안 한 글이 있으면 드로어를 다시 그리지 않는다
    if (polling && state.openId) {
      const old = drawerHost.querySelector("textarea.memo");
      const cur = state.all.find(x => x.alert_id === state.openId);
      if (old && cur && old.dataset.alertId === cur.alert_id && old.value.trim() !== (cur.memo || "").trim()) return;
    }
    const a = state.all.find(x => x.alert_id === state.openId);
    const had = drawerHost.firstChild;
    const keepScroll = had && had.querySelector(".drawer") ? had.querySelector(".drawer").scrollTop : 0;
    clear(drawerHost);
    document.removeEventListener("keydown", onEsc);
    if (!state.openId) return;
    const back = el("div", "drawer-back");
    back.addEventListener("click", closeDrawer);
    const d = el("aside", "drawer", null, { role: "dialog", "aria-modal": "false", "aria-label": "알림 상세" });
    if (!a) {
      d.appendChild(el("p", "empty", state.all.length ? "알림 " + state.openId + " 을(를) 찾을 수 없어요." : ""));
      d.insertBefore(drawerHead(null), d.firstChild);
    } else buildDrawer(d, a);
    append(drawerHost, back, d);
    d.scrollTop = keepScroll;
    if (!had || !had.querySelector(".drawer")) { lastFocus = document.activeElement; const cb = d.querySelector(".drawer-close"); if (cb) cb.focus(); }
    document.addEventListener("keydown", onEsc);
  }
  function onEsc(e) { if (e.key === "Escape" && !document.querySelector(".modal-back")) closeDrawer(); }
  function drawerHead(a) {
    const h = el("div", "drawer-head");
    const left = el("div");
    left.appendChild(el("div", "drawer-id", a ? a.alert_id : "알림 상세"));
    if (a) { const r = el("div", "drawer-chips"); append(r, chip(a.stage, STAGE[a.stage] || a.stage), chip(a.status, STATUS[a.status] || a.status)); left.appendChild(r); }
    const x = el("button", "icon-btn drawer-close", null, { type: "button", "aria-label": "상세 닫기" });
    x.textContent = "✕";
    x.addEventListener("click", closeDrawer);
    return append(h, left, x);
  }
  function section(title, ...kids) { const s = el("section", "d-sec"); s.appendChild(el("h3", "d-title", title)); kids.forEach(k => s.appendChild(k)); return s; }
  function kv(k, v, cls) { const r = el("div", "kv"); r.appendChild(el("span", "k", k)); r.appendChild(el("span", "v" + (cls ? " " + cls : ""), v)); return r; }

  function buildDrawer(d, a) {
    d.appendChild(drawerHead(a));
    const body = el("div", "drawer-body");
    const dt = a.detail || {};
    body.appendChild(section("판정 근거", el("p", "rule-box", dt.rule || "근거 정보가 없어요.")));
    const q = el("div", "kv-grid");
    const rate = dt.prev_close && dt.price ? dt.price / dt.prev_close - 1 : null;
    append(q, kv("종목", (MARKET_NAME[a.market] || "") + " " + a.market), kv("유형", TYPE[a.type] || a.type),
      kv("당시 현재가", dt.price ? won(dt.price) + "원" : "—"), kv("전일 종가", dt.prev_close ? won(dt.prev_close) + "원" : "—"),
      kv("전일 대비", rate == null ? "—" : pct(rate)), kv("값", a.value), kv("발생 시각", fmtTime(a.created_at) + " (KST)"), kv("담당자", a.assignee || "미지정"));
    body.appendChild(section("당시 시세", q));
    const ol = el("ol", "timeline");
    (a.history || []).forEach(h => {
      const li = el("li");
      li.appendChild(el("span", "tl-dot"));
      const bx = el("div");
      bx.appendChild(el("div", "tl-text", h.action));
      bx.appendChild(el("div", "tl-meta", fmtTime(h.at) + " · " + h.by));
      li.appendChild(bx); ol.appendChild(li);
    });
    body.appendChild(section("처리 이력", ol));
    const row = el("div", "btn-row");
    [["checking", "확인 중"], ["done", "조치 완료"], ["false_positive", "오탐 종결"]].forEach(([k, l]) => {
      const b = btn(l, k === a.status ? "on" : "", () => changeStatus(a, k), { "aria-pressed": String(k === a.status) });
      if (k === a.status) b.disabled = true;
      row.appendChild(b);
    });
    body.appendChild(section("상태 변경", row));
    const ta = el("textarea", "input memo", null, { rows: "3", placeholder: "처리 내용을 메모로 남겨 주세요", "aria-label": "메모" });
    ta.value = a.memo || "";
    ta.dataset.alertId = a.alert_id;
    const save = btn("메모 저장", "primary", async () => {
      const text = ta.value.trim();
      await persist(a, { memo: text }, text ? "메모 추가" : null);
    });
    body.appendChild(section("메모", ta, append(el("div", "btn-row end"), save)));
    d.appendChild(body);
  }

  async function persist(a, patch, actionLabel) {
    const ok = await mutate("PATCH", "/api/alerts/" + encodeURIComponent(a.alert_id), Object.assign({ status: a.status, memo: a.memo || "" }, patch));
    const o = overrides[a.alert_id] || { extraHistory: [] };
    Object.assign(o, patch);
    if (patch.status && !a.assignee) o.assignee = ME;
    if (actionLabel) o.extraHistory.push({ at: new Date(nowMs(state.mock)).toISOString(), action: actionLabel, by: ME });
    overrides[a.alert_id] = o;
    const i = state.all.findIndex(x => x.alert_id === a.alert_id);
    state.all[i] = applyOverride(state.raw[a.alert_id]);
    toast(ok ? "저장했어요" : MOCK_SAVE_MSG, ok ? "ok" : "warn");
    draw();
  }
  function changeStatus(a, status) { return persist(a, { status }, STATUS[status] + "(으)로 변경"); }

  async function load() {
    const r = await getJSON("/api/alerts?limit=100", buildAlerts);
    if (!alive) return;
    state.raw = {};
    r.data.forEach(a => { state.raw[a.alert_id] = a; });
    state.all = r.data.map(applyOverride).sort((x, y) => new Date(y.created_at) - new Date(x.created_at));
    state.mock = r.source === "mock";
    ctx.setStatus(state.mock);
    draw();
  }
  await load();
  return {
    refresh: async () => { polling = true; try { await load(); } finally { polling = false; } },
    onParams(p) {
      const id = p.get("id");
      if (p.has("q") && p.get("q") !== state.q) { state.q = p.get("q"); search.value = state.q; state.page = 1; }
      const wasOpen = !!state.openId;
      state.openId = id;
      draw();
      if (wasOpen && !id && lastFocus && lastFocus.focus) lastFocus.focus();
    },
    destroy() { alive = false; document.removeEventListener("keydown", onEsc); }
  };
}
