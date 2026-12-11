import { getJSON, mutate } from "../api.js";
import { buildBlockHistory } from "../mock-extra.js";
import { el, clear, append, chip, fmtTime, fmtRemain, nowMs, MOCK_SAVE_MSG, toast, card, table, emptyRow, td, tdNode, btn, confirmModal, kpiCard, loading } from "../ui.js";

const TEN_MIN = 600000;
const kstDay = ms => new Date(ms + 9 * 3600000).toISOString().slice(0, 10);

export async function mount(root, ctx) {
  let active = [], history = [], mock = false, alive = true, timer = null;
  const removed = {}; // 로컬에서 수동 해제한 사용자|종목
  const localHist = [];

  const rule = card();
  rule.classList.add("rule-card");
  const rt = el("div", "rule-head");
  rt.appendChild(el("h2", "card-title", "차단 규칙"));
  rt.appendChild(el("span", "chip caution", "팀 가정값"));
  rule.appendChild(rt);
  rule.appendChild(el("p", "rule-text", "위험 단계 종목에서 당일 누적 거래대금이 해당 종목 7일 평균 일거래대금의 1% 이상인 사용자 → 10분 차단"));
  rule.appendChild(el("p", "muted", "법적 기준이 아니라 팀이 임의로 정한 값이에요. 변경은 백엔드 설정에서 해요."));

  const kpis = el("section", "kpi-row three", null, { "aria-label": "차단 통계" });

  const ac = card("진행 중 차단");
  const at = table([{ label: "사용자" }, { label: "종목" }, { label: "거래대금 비율", cls: "num" }, { label: "시작" }, { label: "해제 예정" }, { label: "남은 시간", cls: "num" }, { label: "수동 해제" }], "진행 중인 차단 목록");
  ac.appendChild(at.wrap);

  const hc = card("차단 이력", "최근 20건");
  const ht = table([{ label: "사용자" }, { label: "종목" }, { label: "거래대금 비율", cls: "num" }, { label: "시작" }, { label: "해제" }, { label: "해제 사유" }], "차단 이력");
  hc.appendChild(ht.wrap);
  append(root, rule, kpis, ac, hc);
  at.tbody.appendChild(el("tr")).appendChild(loading());

  const remainCells = [];
  const now = () => nowMs(mock);

  function drawKpis() {
    const today = kstDay(now());
    const tHist = history.concat(localHist).filter(h => kstDay(new Date(h.blocked_at).getTime()) === today);
    const nActive = active.length;
    const ratios = tHist.map(h => h.ratio_pct).concat(active.map(a => a.ratio_pct));
    const avg = ratios.length ? ratios.reduce((s, v) => s + v, 0) / ratios.length : 0;
    clear(kpis);
    append(kpis,
      kpiCard("#DC2626", "#FEE2E2", "block", "오늘 차단 수", tHist.length + nActive, "건", null),
      kpiCard("#5B4CF5", "#EEECFE", "flag", "평균 거래대금 비율", avg.toFixed(2), "%", null),
      kpiCard("#F59E0B", "#FEF3C7", "check", "수동 해제 수", tHist.filter(h => h.reason === "manual").length, "건", null));
  }

  function drawActive() {
    clear(at.tbody); remainCells.length = 0;
    if (!active.length) return emptyRow(at.tbody, 7, "진행 중인 차단이 없어요.");
    active.forEach(b => {
      const until = new Date(b.blocked_until).getTime();
      const tr = el("tr");
      tr.appendChild(td(b.user, "strong"));
      tr.appendChild(td(b.market));
      tr.appendChild(td(b.ratio_pct.toFixed(2) + "%", "num"));
      tr.appendChild(td(fmtTime(new Date(until - TEN_MIN).toISOString())));
      tr.appendChild(td(fmtTime(b.blocked_until)));
      const rc = el("td", "num remain"); remainCells.push([rc, until]); tr.appendChild(rc);
      const rb = btn("수동 해제", "sm danger-o", () => release(b), { "aria-label": b.user + " " + b.market + " 차단 수동 해제" });
      tr.appendChild(tdNode(rb));
      at.tbody.appendChild(tr);
    });
    tick();
  }
  function tick() {
    const n = now();
    remainCells.forEach(([c, until]) => {
      const s = Math.ceil((until - n) / 1000);
      c.textContent = fmtRemain(s);
      c.classList.toggle("expired", s <= 0);
    });
  }

  function drawHistory() {
    clear(ht.tbody);
    const rows = localHist.concat(history).slice(0, 20);
    if (!rows.length) return emptyRow(ht.tbody, 6, "차단 이력이 없어요.");
    rows.forEach(h => {
      const tr = el("tr");
      tr.appendChild(td(h.user, "strong"));
      tr.appendChild(td(h.market));
      tr.appendChild(td(h.ratio_pct.toFixed(2) + "%", "num"));
      tr.appendChild(td(fmtTime(h.blocked_at)));
      tr.appendChild(td(fmtTime(h.released_at)));
      tr.appendChild(tdNode(chip(h.reason === "manual" ? "checking" : "normal", h.reason === "manual" ? "수동 해제" : "자동 만료")));
      ht.tbody.appendChild(tr);
    });
  }

  async function release(b) {
    const ok = await confirmModal("차단 수동 해제", b.user + " (" + b.market + ") 사용자의 차단을 지금 해제할까요? 해제 후에는 바로 거래할 수 있어요.", "해제하기", true);
    if (!ok) return;
    const saved = await mutate("POST", "/api/blocks/" + encodeURIComponent(b.user) + "/release", { market: b.market });
    removed[b.user + "|" + b.market] = true;
    const until = new Date(b.blocked_until).getTime();
    localHist.unshift({ user: b.user, market: b.market, ratio_pct: b.ratio_pct, blocked_at: new Date(until - TEN_MIN).toISOString(), released_at: new Date(now()).toISOString(), reason: "manual" });
    active = active.filter(x => x !== b);
    toast(saved ? "차단을 해제했어요" : MOCK_SAVE_MSG, saved ? "ok" : "warn");
    drawAll();
  }

  function drawAll() { drawKpis(); drawActive(); drawHistory(); }

  async function load() {
    const [a, h] = await Promise.all([getJSON("/api/blocks/active", "blocks"), getJSON("/api/blocks/history?limit=20", buildBlockHistory)]);
    if (!alive) return;
    mock = a.source === "mock" || h.source === "mock";
    ctx.setStatus(mock);
    active = a.data.filter(x => !removed[x.user + "|" + x.market]);
    history = h.data;
    drawAll();
  }
  await load();
  timer = setInterval(tick, 1000);
  return { refresh: load, destroy() { alive = false; clearInterval(timer); } };
}
