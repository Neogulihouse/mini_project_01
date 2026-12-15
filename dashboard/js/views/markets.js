import { getJSON } from "../api.js";
import { buildHistory } from "../mock-extra.js";
import { priceChart, volumeChart } from "../charts2.js";
import { el, clear, append, chip, fmtDate, won, pct, compact, STAGE, MARKET_NAME, MARKETS, card, table, td, tdNode, loading, kpiCard } from "../ui.js";

export async function mount(root, ctx) {
  let sel = MARKETS[0];
  let markets = [], alive = true, token = 0, mockM = false, mockH = false;
  let drawnKey = "";  // 마지막으로 그린 일자별 시세(종목+데이터). 같으면 다시 그리지 않는다

  const tabs = el("section", "market-row tabs", null, { "aria-label": "종목 선택" });
  const info = el("section", "kpi-row mk-info", null, { "aria-label": "선택 종목 요약" });
  const pc = card("가격 추이", "최근 7일 · 종가");
  const pchart = el("div", "chart-box");
  const plegend = el("ul", "legend-inline");
  append(plegend, ...[["#DC2626", "위험 ±20%"], ["#F97316", "경고 ±15%"], ["#F59E0B", "주의 ±8%"], ["#8A91A8", "전일 종가"]].map(l => {
    const li = el("li"); const s = el("span", "sw"); s.style.background = l[0]; li.appendChild(s); li.appendChild(el("span", null, l[1])); return li;
  }));
  const pnote = el("p", "muted note");
  append(pc, plegend, pchart, pnote);
  const vc = card("거래량", "최근 7일 · 7일 평균 대비");
  const vchart = el("div", "chart-box");
  const vlegend = el("p", "muted note", "검은 선은 7일 평균, 빨간 점선은 평균 +20% 기준선이에요. 기준선을 넘은 날은 진한 보라색(▲)으로 표시해요.");
  append(vc, vchart, vlegend);
  const tc = card("일자별 시세");
  const tt = table([{ label: "일자" }, { label: "시가", cls: "num" }, { label: "종가", cls: "num" }, { label: "등락률", cls: "num" }, { label: "거래량", cls: "num" }, { label: "거래대금", cls: "num" }], "일자별 시세");
  tc.appendChild(tt.wrap);
  append(root, tabs, info, append(el("div", "chart-row even"), pc, vc), tc);
  const price = v => v > 0 ? won(v) + "원" : "—";

  function drawTabs() {
    clear(tabs);
    markets.slice(0, 3).forEach(m => {
      const on = m.market === sel;
      const b = el("button", "mkt mkt-btn" + (on ? " on" : ""), null, { type: "button", "aria-pressed": String(on) });
      const top = el("div", "mkt-top");
      const name = el("span", "mkt-name", m.name); name.appendChild(el("span", "mkt-code", m.market));
      append(top, name, chip(m.stage, STAGE[m.stage] || m.stage));
      b.appendChild(top);
      b.appendChild(el("div", "mkt-price" + (m.trade_price ? "" : " na"), m.trade_price ? won(m.trade_price) + "원" : "—"));
      b.appendChild(el("span", "chg " + (m.signed_change_rate >= 0 ? "up" : "down"), (m.signed_change_rate >= 0 ? "▲ " : "▼ ") + pct(m.signed_change_rate)));
      b.addEventListener("click", () => { sel = m.market; drawTabs(); drawInfo(); loadHistory(); });
      tabs.appendChild(b);
    });
  }
  function drawInfo() {
    const m = markets.find(x => x.market === sel);
    clear(info);
    if (!m) return;
    const c1 = kpiCard("#5B4CF5", "#EEECFE", "flag", "현재가", m.trade_price ? won(m.trade_price) : "—", m.trade_price ? "원" : "", el("div", "kpi-delta", m.trade_price ? "실시간 기준" : "가격 미수집"));
    const c2 = kpiCard("#5F667A", "#EEF0F6", "clock", "전일 종가", m.prev_closing_price ? won(m.prev_closing_price) : "—", m.prev_closing_price ? "원" : "", el("div", "kpi-delta", "등락률·단계 기준값"));
    const c3 = kpiCard(m.signed_change_rate >= 0 ? "#DC2626" : "#1D4ED8", m.signed_change_rate >= 0 ? "#FEE2E2" : "#DBEAFE", "bell", "전일 대비 등락률", pct(m.signed_change_rate), "", el("div", "kpi-delta", m.signed_change_rate >= 0 ? "▲ 상승" : "▼ 하락"));
    const c4 = kpiCard("#F59E0B", "#FEF3C7", "block", "현재 단계", STAGE[m.stage] || m.stage, "", el("div", "kpi-delta", m.stage === "normal" ? "기준 이내" : "기준 초과 · 감시 중"));
    append(info, c1, c2, c3, c4);
  }

  // quiet: 1초 주기 새로고침. 표를 비우지 않고, 데이터가 바뀐 경우에만 다시 그린다 (스크롤·높이 흔들림 방지)
  async function loadHistory(quiet) {
    const my = ++token;
    if (!quiet) { drawnKey = ""; clear(tt.tbody); tt.tbody.appendChild(el("tr")).appendChild(loading()); }
    const r = await getJSON("/api/markets/" + encodeURIComponent(sel) + "/history?days=7", () => buildHistory(sel));
    if (!alive || my !== token) return;
    mockH = r.source === "mock"; ctx.setStatus(mockM || mockH);
    const hist = r.data;
    const m = markets.find(x => x.market === sel);
    let base = m && m.prev_closing_price > 0 ? m.prev_closing_price : 0;
    const key = sel + "|" + base + "|" + JSON.stringify(hist);
    if (key === drawnKey) return;
    drawnKey = key;
    pnote.textContent = "";
    if (!base) {
      const valid = hist.filter(h => h.close > 0);
      base = valid.length ? valid[valid.length - 1].close : 0;
      const lastDate = valid.length ? fmtDate(valid[valid.length - 1].date) : "";
      pnote.textContent = "전일 종가가 수집되지 않아 기준선은 직전 종가(" + lastDate + ") 기준으로 그렸어요. 가격이 없는 날은 '미수집'으로 표시해요.";
    }
    clear(pchart); clear(vchart);
    priceChart(pchart, hist, base, (MARKET_NAME[sel] || sel) + " 종가");
    volumeChart(vchart, hist, (MARKET_NAME[sel] || sel) + " 거래량");
    clear(tt.tbody);
    hist.slice().reverse().forEach(h => {
      const tr = el("tr");
      tr.appendChild(td(fmtDate(h.date)));
      tr.appendChild(td(price(h.open), "num"));
      tr.appendChild(td(price(h.close), "num"));
      if (h.open > 0 && h.close > 0) { const r2 = h.close / h.open - 1; tr.appendChild(tdNode(el("span", "chg " + (r2 >= 0 ? "up" : "down"), pct(r2)), "num")); }
      else tr.appendChild(td("—", "num"));
      tr.appendChild(td(compact(h.volume), "num"));
      tr.appendChild(td(h.trade_value > 0 ? compact(h.trade_value) + "원" : "—", "num"));
      tt.tbody.appendChild(tr);
    });
  }

  async function load(quiet) {
    const r = await getJSON("/api/markets", "markets");
    if (!alive) return;
    markets = r.data; mockM = r.source === "mock";
    if (!markets.some(m => m.market === sel) && markets.length) sel = markets[0].market;
    drawTabs(); drawInfo();
    await loadHistory(quiet);
  }
  await load(false);
  return { refresh: () => load(true), destroy() { alive = false; } };
}
