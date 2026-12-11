import { loadAll, getJSON } from "../api.js";
import { renderDonut, renderLine } from "../charts.js";
import { el, clear, append, icon, chip, fmtTime, won, pct, STAGE, STATUS, TYPE, STAGE_RANGE, kpiCard, deltaNode, table, emptyRow, td, tdNode, card } from "../ui.js";

function sign(n) { return n > 0 ? "+" : n < 0 ? "−" : ""; }

function renderMarkets(box, list) {
  clear(box);
  list.slice(0, 3).forEach(m => {
    const c = el("article", "mkt");
    const top = el("div", "mkt-top");
    const name = el("span", "mkt-name", m.name);
    name.appendChild(el("span", "mkt-code", m.market));
    top.appendChild(name);
    top.appendChild(chip(m.stage, STAGE[m.stage] || m.stage));
    c.appendChild(top);
    const price = el("div", "mkt-price" + (m.trade_price ? "" : " na"));
    if (m.trade_price) { price.appendChild(document.createTextNode(won(m.trade_price))); price.appendChild(el("span", "won", "원")); }
    else price.textContent = "—";
    c.appendChild(price);
    const sub = el("div", "mkt-sub");
    sub.appendChild(document.createTextNode(m.trade_price ? "전일 대비 " : "가격 미수집 · 전일 대비 "));
    sub.appendChild(el("span", "chg " + (m.signed_change_rate >= 0 ? "up" : "down"), (m.signed_change_rate >= 0 ? "▲ " : "▼ ") + pct(m.signed_change_rate)));
    c.appendChild(sub);
    box.appendChild(c);
  });
}

function renderKPIs(box, s) {
  clear(box);
  const d = (cls, strong, rest) => deltaNode(cls, strong, rest);
  append(box,
    kpiCard("#5B4CF5", "#EEECFE", "bell", "이번 주 알림", s.week_alerts, "건",
      d(s.week_alerts_delta_pct > 0 ? "bad" : "good", (s.week_alerts_delta_pct > 0 ? "▲ " : "▼ ") + sign(s.week_alerts_delta_pct) + Math.abs(s.week_alerts_delta_pct) + "%", "지난주 대비")),
    kpiCard("#DC2626", "#FEE2E2", "block", "차단된 사용자", s.blocked_users, "명",
      d(s.blocked_users_delta > 0 ? "bad" : "good", (s.blocked_users_delta > 0 ? "▲ " : "▼ ") + sign(s.blocked_users_delta) + Math.abs(s.blocked_users_delta) + "명", "지난주 대비")),
    kpiCard("#F59E0B", "#FEF3C7", "flag", "오탐률", s.false_positive_rate, "%",
      d(s.false_positive_delta_pp <= 0 ? "good" : "bad", (s.false_positive_delta_pp <= 0 ? "▼ " : "▲ ") + sign(s.false_positive_delta_pp) + Math.abs(s.false_positive_delta_pp) + "%p", "지난주 대비")));
  const gap = s.sla_rate - s.sla_target;
  box.appendChild(kpiCard("#16A34A", "#DCFCE7", "check", "SLA 준수율", s.sla_rate, "%",
    d(gap >= 0 ? "good" : "bad", (gap >= 0 ? "▲ " : "▼ ") + sign(gap) + Math.abs(gap) + "%p", "목표 " + s.sla_target + "% 대비")));
}

function renderStages(donut, legend, st) {
  const items = [
    { label: "주의 " + STAGE_RANGE.caution, value: st.caution || 0, color: "#F59E0B" },
    { label: "경고 " + STAGE_RANGE.warning, value: st.warning || 0, color: "#F97316" },
    { label: "위험 " + STAGE_RANGE.danger, value: st.danger || 0, color: "#DC2626" },
    { label: "거래량 급증", value: st.volume || 0, color: "#5B4CF5" }
  ];
  renderDonut(donut, items, { title: "단계별 알림 분포" });
  clear(legend);
  items.forEach(i => {
    const li = el("li");
    const sw = el("span", "sw"); sw.style.background = i.color; li.appendChild(sw);
    li.appendChild(el("span", null, i.label));
    li.appendChild(el("span", "lv", i.value + "건"));
    legend.appendChild(li);
  });
}

function renderAlerts(body, list, go) {
  clear(body);
  if (!list.length) return emptyRow(body, 7, "표시할 알림이 없습니다");
  list.forEach(a => {
    const tr = el("tr", "row-link");
    const idc = el("td", "id");
    const link = el("a", null, a.alert_id, { href: "#/alerts?id=" + encodeURIComponent(a.alert_id), "aria-label": a.alert_id + " 상세 보기" });
    idc.appendChild(link); tr.appendChild(idc);
    tr.appendChild(td(a.market));
    tr.appendChild(td(TYPE[a.type] || a.type));
    tr.appendChild(tdNode(chip(a.stage, STAGE[a.stage] || a.stage)));
    tr.appendChild(td(a.value, "num"));
    tr.appendChild(tdNode(chip(a.status, STATUS[a.status] || a.status)));
    tr.appendChild(td(fmtTime(a.created_at)));
    tr.addEventListener("click", e => { if (e.target !== link) go("#/alerts?id=" + encodeURIComponent(a.alert_id)); });
    body.appendChild(tr);
  });
}

export function mount(root, ctx) {
  const markets = el("section", "market-row", null, { "aria-label": "종목 시세" });
  const kpis = el("section", "kpi-row", null, { "aria-label": "요약 지표" });
  const donut = el("div", "donut"), legend = el("ul", "legend"), line = el("div", "line");
  const c1 = card("단계별 알림 분포"); c1.appendChild(append(el("div", "donut-wrap"), donut, legend));
  const c2 = card("일별 적출 알림", "최근 7일"); c2.appendChild(line);
  const c3 = card("최근 알림");
  const t = table([{ label: "알림 ID" }, { label: "종목" }, { label: "유형" }, { label: "단계" }, { label: "값", cls: "num" }, { label: "상태" }, { label: "발생 시각" }], "최근 알림");
  c3.appendChild(t.wrap);
  append(root, markets, kpis, append(el("div", "chart-row"), c1, c2), c3);

  let busy = false, alive = true;
  async function refresh() {
    if (busy) return;
    busy = true;
    try {
      const d = await loadAll();
      if (!alive) return;
      renderMarkets(markets, d.markets);
      renderKPIs(kpis, d.summary);
      renderStages(donut, legend, d.stages);
      renderLine(line, d.daily.map(x => ({ label: x.date.slice(5).replace("-", "/"), value: x.count })), { title: "일별 적출 알림" });
      renderAlerts(t.tbody, d.alerts, ctx.go);
      ctx.setStatus(d.isMock);
    } finally { busy = false; }
  }
  refresh();

  // 시세 카드만 1초마다 따로 갱신 (백엔드 prices/latest.json 값. 수집기가 꺼져 있으면 DB 최신 1분 시세)
  const PRICE_MS = 1000;
  const priceTimer = setInterval(async () => {
    if (!alive || busy || document.hidden) return;
    const r = await getJSON("/api/markets", "markets");
    if (alive && r.source === "api") renderMarkets(markets, r.data);
  }, PRICE_MS);

  return { refresh, destroy() { alive = false; clearInterval(priceTimer); } };
}
