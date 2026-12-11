import { getJSON, mutate } from "../api.js";
import { buildCases, buildAlerts } from "../mock-extra.js";
import { el, clear, append, chip, fmtTime, STAGE, STATUS, TYPE, MARKET_NAME, MOCK_SAVE_MSG, toast, card, btn, confirmModal, loading } from "../ui.js";

const CASE_STATUS = { investigating: "조사 중", closed: "종결" };
const overrides = {};
const ME = "진성현";

export async function mount(root, ctx) {
  let cases = [], alertsById = {}, selected = null, alive = true, mock = false;
  const wrap = el("div", "split");
  const listCard = card("사건 목록");
  const list = el("ul", "case-list");
  listCard.appendChild(list);
  const detail = el("section", "card detail", null, { "aria-live": "polite" });
  append(wrap, listCard, detail);
  root.appendChild(wrap);
  detail.appendChild(loading());

  function view(c) { return Object.assign({}, c, overrides[c.case_id] || {}); }

  function drawList() {
    clear(list);
    cases.forEach(raw => {
      const c = view(raw);
      const li = el("li");
      const b = el("button", "case-item" + (selected === c.case_id ? " sel" : ""), null, { type: "button", "aria-pressed": String(selected === c.case_id) });
      const top = el("div", "case-top");
      top.appendChild(el("span", "case-id", c.case_id));
      top.appendChild(chip(c.status === "closed" ? "done" : "checking", CASE_STATUS[c.status]));
      b.appendChild(top);
      const mid = el("div", "case-mid");
      mid.appendChild(el("span", null, (MARKET_NAME[c.market] || "") + " " + c.market.replace("KRW-", "")));
      mid.appendChild(chip(c.top_stage, "최고 " + (STAGE[c.top_stage] || c.top_stage)));
      b.appendChild(mid);
      b.appendChild(el("div", "case-meta", "연결 알림 " + c.alert_ids.length + "건 · 담당 " + c.assignee + " · " + fmtTime(c.created_at)));
      b.addEventListener("click", () => select(c.case_id, true));
      li.appendChild(b); list.appendChild(li);
    });
  }

  async function select(id, scroll) {
    selected = id;
    drawList();
    const raw = cases.find(c => c.case_id === id);
    const r = await getJSON("/api/cases/" + encodeURIComponent(id), () => raw);
    if (!alive || selected !== id) return;
    if (r.source === "api" && r.data && r.data.case_id) { cases[cases.indexOf(raw)] = r.data; }
    drawDetail();
    if (scroll && window.matchMedia("(max-width: 1023px)").matches) detail.scrollIntoView({ block: "start", behavior: "smooth" });
  }

  async function patch(c, body, msg) {
    const ok = await mutate("PATCH", "/api/cases/" + encodeURIComponent(c.case_id), body);
    overrides[c.case_id] = Object.assign({}, overrides[c.case_id] || {}, body);
    toast(ok ? msg : MOCK_SAVE_MSG, ok ? "ok" : "warn");
    drawList(); drawDetail();
  }

  function drawDetail() {
    clear(detail);
    const raw = cases.find(c => c.case_id === selected);
    if (!raw) { detail.appendChild(el("p", "empty", "왼쪽에서 사건을 선택해 주세요.")); return; }
    const c = view(raw);
    const head = el("div", "detail-head");
    const h = el("h2", "card-title", c.case_id + " · " + (MARKET_NAME[c.market] || c.market));
    h.style.margin = "0";
    head.appendChild(h);
    append(head, chip(c.status === "closed" ? "done" : "checking", CASE_STATUS[c.status]), chip(c.top_stage, "최고 " + (STAGE[c.top_stage] || c.top_stage)));
    detail.appendChild(head);
    detail.appendChild(el("p", "case-summary", c.summary));
    const g = el("div", "kv-grid");
    [["담당자", c.assignee], ["생성 시각", fmtTime(c.created_at) + " (KST)"], ["종목", c.market], ["연결 알림", c.alert_ids.length + "건"]].forEach(([k, v]) => {
      const r = el("div", "kv"); r.appendChild(el("span", "k", k)); r.appendChild(el("span", "v", v)); g.appendChild(r);
    });
    detail.appendChild(g);

    detail.appendChild(el("h3", "d-title", "연결 알림"));
    const ul = el("ul", "linked");
    c.alert_ids.forEach(id => {
      const a = alertsById[id];
      const li = el("li");
      const b = el("a", "linked-item", null, { href: "#/alerts?id=" + id });
      b.appendChild(el("span", "id", id));
      b.appendChild(el("span", null, a ? (TYPE[a.type] + " · " + a.value) : ""));
      if (a) { b.appendChild(chip(a.stage, STAGE[a.stage] || a.stage)); b.appendChild(chip(a.status, STATUS[a.status] || a.status)); }
      li.appendChild(b); ul.appendChild(li);
    });
    detail.appendChild(ul);

    detail.appendChild(el("h3", "d-title", "시간순 타임라인"));
    const ol = el("ol", "timeline");
    (c.timeline || []).forEach(t => {
      const li = el("li");
      li.appendChild(el("span", "tl-dot " + (t.kind === "block" ? "red" : "")));
      const bx = el("div");
      bx.appendChild(el("div", "tl-text", t.text));
      bx.appendChild(el("div", "tl-meta", fmtTime(t.at) + (t.alert_id ? " · " + t.alert_id : "")));
      li.appendChild(bx); ol.appendChild(li);
    });
    detail.appendChild(ol);

    detail.appendChild(el("h3", "d-title", "조사 메모"));
    const ta = el("textarea", "input memo", null, { rows: "3", placeholder: "조사 내용을 기록하세요", "aria-label": "조사 메모" });
    ta.value = c.memo || "";
    detail.appendChild(ta);
    const row = el("div", "btn-row end");
    row.appendChild(btn("메모 저장", "", () => patch(c, { memo: ta.value.trim() }, "메모를 저장했어요")));
    if (c.status !== "closed") {
      row.appendChild(btn("사건 종결", "primary", async () => {
        const ok = await confirmModal(c.case_id + " 종결", "이 사건을 종결할까요? 연결된 알림 " + c.alert_ids.length + "건은 그대로 유지돼요.", "종결하기", false);
        if (ok) patch(c, { status: "closed", memo: ta.value.trim() }, "사건을 종결했어요");
      }));
    } else {
      row.appendChild(btn("조사 재개", "", () => patch(c, { status: "investigating" }, "조사를 재개했어요")));
    }
    detail.appendChild(row);
  }

  async function load() {
    const [cr, ar] = await Promise.all([getJSON("/api/cases", buildCases), getJSON("/api/alerts?limit=100", buildAlerts)]);
    if (!alive) return;
    cases = cr.data;
    alertsById = {}; ar.data.forEach(a => { alertsById[a.alert_id] = a; });
    mock = cr.source === "mock" || ar.source === "mock";
    ctx.setStatus(mock);
    drawList();
    if (!selected && cases.length) select(cases[0].case_id, false);
    else if (selected) drawDetail();
    if (!cases.length) { clear(detail); detail.appendChild(el("p", "empty", "등록된 사건이 없어요.")); }
  }
  await load();
  return { refresh: async () => { if (document.activeElement && document.activeElement.tagName === "TEXTAREA") return; if (document.querySelector(".modal-back")) return; await load(); }, destroy() { alive = false; } };
}
