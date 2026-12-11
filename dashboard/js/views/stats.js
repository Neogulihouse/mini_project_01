import { getJSON } from "../api.js";
import { buildStats } from "../mock-extra.js";
import { stackedBars, STACK_LEGEND, hbars, rateLine } from "../charts2.js";
import { renderDonut } from "../charts.js";
import { el, clear, append, kpiCard, deltaNode, card, segmented, TYPE, STAGE_COLOR, MARKET_NAME, loading } from "../ui.js";

export async function mount(root, ctx) {
  let days = 7, alive = true, token = 0;
  const bar = el("div", "filters");
  bar.appendChild(segmented([{ value: 7, label: "최근 7일" }, { value: 30, label: "최근 30일" }], 7, v => { days = v; load(); }, "기간 선택"));
  const kpis = el("section", "kpi-row", null, { "aria-label": "통계 요약" });
  const c1 = card("일별 알림", "단계별 누적");
  const l1 = el("ul", "legend-inline");
  STACK_LEGEND.forEach(l => { const li = el("li"); const s = el("span", "sw"); s.style.background = l.color; li.appendChild(s); li.appendChild(el("span", null, l.label)); l1.appendChild(li); });
  const b1 = el("div", "chart-box"); append(c1, l1, b1);
  const c2 = card("유형별 비율");
  const donut = el("div", "donut"), legend = el("ul", "legend");
  c2.appendChild(append(el("div", "donut-wrap"), donut, legend));
  const c3 = card("종목별 알림 수");
  const b3 = el("div", "chart-box"); c3.appendChild(b3);
  const c4 = card("오탐률 추이", "일별 %");
  const b4 = el("div", "chart-box"); c4.appendChild(b4);
  append(root, bar, kpis, append(el("div", "chart-row wide"), c1, c2), append(el("div", "chart-row even"), c3, c4));
  kpis.appendChild(loading());

  const TYPE_COLOR = { price_up: "#DC2626", price_down: "#1D4ED8", volume: "#5B4CF5", block: "#F97316" };
  const sgn = n => (n > 0 ? "+" : n < 0 ? "−" : "") + Math.abs(n);
  function draw(s) {
    const k = s.kpi;
    clear(kpis);
    append(kpis,
      kpiCard("#5B4CF5", "#EEECFE", "bell", "총 알림", k.total_alerts, "건", deltaNode(k.total_delta_pct > 0 ? "bad" : "good", (k.total_delta_pct > 0 ? "▲ +" : "▼ ") + k.total_delta_pct + "%", "이전 기간 대비")),
      kpiCard("#F59E0B", "#FEF3C7", "flag", "오탐률", k.fp_rate, "%", deltaNode(k.fp_delta_pp <= 0 ? "good" : "bad", (k.fp_delta_pp <= 0 ? "▼ " : "▲ ") + sgn(k.fp_delta_pp) + "%p", "이전 기간 대비")),
      kpiCard("#0EA5E9", "#E0F2FE", "clock", "평균 처리 시간", k.avg_handle_min, "분", deltaNode(k.avg_handle_delta_min <= 0 ? "good" : "bad", (k.avg_handle_delta_min <= 0 ? "▼ " : "▲ ") + sgn(k.avg_handle_delta_min) + "분", "이전 기간 대비")),
      kpiCard("#16A34A", "#DCFCE7", "check", "SLA 준수율", k.sla_rate, "%", deltaNode(k.sla_rate >= k.sla_target ? "good" : "bad", (k.sla_rate >= k.sla_target ? "▲ " : "▼ ") + sgn(k.sla_rate - k.sla_target) + "%p", "목표 " + k.sla_target + "% 대비")));
    clear(b1); stackedBars(b1, s.daily, "일별 알림 단계별 누적");
    const items = Object.keys(TYPE).map(t => ({ label: TYPE[t], value: (s.by_type || {})[t] || 0, color: TYPE_COLOR[t] }));
    renderDonut(donut, items, { title: "유형별 비율" });
    clear(legend);
    const total = items.reduce((a, i) => a + i.value, 0) || 1;
    items.forEach(i => {
      const li = el("li"); const sw = el("span", "sw"); sw.style.background = i.color; li.appendChild(sw);
      li.appendChild(el("span", null, i.label));
      li.appendChild(el("span", "lv", i.value + "건 · " + Math.round(i.value / total * 100) + "%"));
      legend.appendChild(li);
    });
    clear(b3);
    hbars(b3, Object.keys(s.by_market).map(m => ({ label: (MARKET_NAME[m] || m), value: s.by_market[m], color: "#5B4CF5" })).sort((a, b) => b.value - a.value), "종목별 알림 수");
    clear(b4); rateLine(b4, s.fp_trend.map(p => ({ date: p.date, value: p.rate })), "오탐률 추이", "%");
  }
  async function load() {
    const my = ++token;
    const r = await getJSON("/api/stats?days=" + days, () => buildStats(days));
    if (!alive || my !== token) return;
    ctx.setStatus(r.source === "mock");
    draw(r.data);
  }
  await load();
  return { refresh: load, destroy() { alive = false; } };
}
