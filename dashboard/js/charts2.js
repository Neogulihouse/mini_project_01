// 추가 SVG 차트 (외부 라이브러리 없음). 모든 draw 함수는 폭을 받아 글자 크기를 유지한다.
import { svg, clear, el, won, compact, fmtDate, STAGE_COLOR } from "./ui.js";

function axisFmt(v) {
  if (v >= 1e8) return (v / 1e8).toFixed(1).replace(/\.0$/, "") + "억";
  if (v >= 1e4) return Math.round(v / 1e4).toLocaleString("ko-KR") + "만";
  return Math.round(v).toLocaleString("ko-KR");
}

// 컨테이너 폭에 맞춰 다시 그리기
export function responsive(container, draw) {
  let last = 0;
  function run() {
    const w = Math.max(280, Math.round(container.clientWidth || 560));
    if (Math.abs(w - last) < 6) return;
    last = w; clear(container); draw(w);
  }
  // 같은 칸에 다시 그리면 이전 감시를 끊는다 (안 끊으면 예전 데이터로 다시 그리는 감시가 계속 쌓인다)
  if (container._stopResize) container._stopResize();
  run();
  if (typeof ResizeObserver !== "undefined") {
    const ro = new ResizeObserver(run); ro.observe(container);
    container._stopResize = () => ro.disconnect();
  } else {
    window.addEventListener("resize", run);
    container._stopResize = () => window.removeEventListener("resize", run);
  }
}

function root(container, w, h, label) {
  return svg("svg", { viewBox: "0 0 " + w + " " + h, width: w, height: h, class: "chart-svg", role: "img", "aria-label": label }, container);
}
function txt(parent, x, y, s, cls, anchor) {
  const t = svg("text", { x, y, class: cls || "axis-text", "text-anchor": anchor || "middle" }, parent);
  t.textContent = s; return t;
}
function niceMax(v) {
  const p = Math.pow(10, Math.floor(Math.log10(Math.max(v, 1))));
  const n = v / p;
  return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * p;
}
function xLabels(g, pts, x, y, step) {
  pts.forEach((p, i) => { if (i % step === 0 || i === pts.length - 1) txt(g, x(i), y, fmtDate(p.date || p.label)); });
}

// 가격 라인 + 전일 종가 기준 ±8/15/20% 기준선
export function priceChart(container, hist, base, title) {
  responsive(container, W => {
    const H = 280, pl = 64, pr = 56, pt = 14, pb = 28;
    const s = root(container, W, H, title + ": " + hist.map(h => fmtDate(h.date) + " " + (h.close ? won(h.close) + "원" : "가격 미수집")).join(", "));
    const hasBase = base > 0;
    const closes = hist.map(h => h.close).filter(v => v > 0);
    let lo = Math.min.apply(null, closes), hi = Math.max.apply(null, closes);
    if (hasBase) { lo = Math.min(lo, base * 0.79); hi = Math.max(hi, base * 1.21); } else { lo *= 0.98; hi *= 1.02; }
    const x = i => pl + i * (W - pl - pr) / Math.max(1, hist.length - 1);
    const y = v => pt + (1 - (v - lo) / (hi - lo)) * (H - pt - pb);
    for (let i = 0; i <= 4; i++) {
      const v = lo + (hi - lo) * i / 4;
      svg("line", { x1: pl, x2: W - pr, y1: y(v), y2: y(v), class: "grid-line" }, s);
      txt(s, pl - 8, y(v) + 4, axisFmt(v), "axis-text", "end");
    }
    if (hasBase) {
      [[0.2, "#DC2626", "위험 ±20%"], [0.15, "#F97316", "경고 ±15%"], [0.08, "#F59E0B", "주의 ±8%"]].forEach(r => {
        [1, -1].forEach(sg => {
          svg("line", { x1: pl, x2: W - pr, y1: y(base * (1 + sg * r[0])), y2: y(base * (1 + sg * r[0])), stroke: r[1], "stroke-width": 1.4, "stroke-dasharray": "5 4" }, s);
        });
        txt(s, W - pr + 4, y(base * (1 + r[0])) + 4, "±" + (r[0] * 100) + "%", "axis-text lbl-" + r[0] * 100, "start");
      });
      svg("line", { x1: pl, x2: W - pr, y1: y(base), y2: y(base), stroke: "#8A91A8", "stroke-width": 1 }, s);
      txt(s, W - pr + 4, y(base) + 4, "전일 종가", "axis-text", "start");
    }
    let d = "", pen = false;
    hist.forEach((h, i) => { if (h.close > 0) { d += (pen ? "L" : "M") + x(i).toFixed(1) + " " + y(h.close).toFixed(1) + " "; pen = true; } else pen = false; });
    svg("path", { d, class: "line-path" }, s);
    hist.forEach((h, i) => {
      if (h.close > 0) svg("circle", { cx: x(i), cy: y(h.close), r: i === hist.length - 1 ? 5 : 3.5, class: i === hist.length - 1 ? "line-last" : "line-dot" }, s);
      else txt(s, i === hist.length - 1 ? x(i) - 4 : x(i), (hasBase ? y(base * 0.885) : H / 2) + 4, "미수집", "axis-text", i === hist.length - 1 ? "end" : "middle");
    });
    xLabels(s, hist, x, H - 8, W < 420 ? 2 : 1);
  });
}

// 거래량 막대 + 7일 평균선 + 평균 +20% 기준선
export function volumeChart(container, hist, title) {
  responsive(container, W => {
    const H = 240, pl = 56, pr = 64, pt = 14, pb = 28;
    const avg = hist.reduce((a, h) => a + h.volume, 0) / hist.length, thr = avg * 1.2;
    const s = root(container, W, H, title + ": " + hist.map(h => fmtDate(h.date) + " " + compact(h.volume)).join(", ") + ", 7일 평균 " + compact(avg));
    const max = niceMax(Math.max(thr, Math.max.apply(null, hist.map(h => h.volume))) * 1.05);
    const y = v => pt + (1 - v / max) * (H - pt - pb);
    const bw = (W - pl - pr) / hist.length;
    for (let i = 0; i <= 4; i++) {
      const v = max * i / 4;
      svg("line", { x1: pl, x2: W - pr, y1: y(v), y2: y(v), class: "grid-line" }, s);
      txt(s, pl - 8, y(v) + 4, axisFmt(v), "axis-text", "end");
    }
    hist.forEach((h, i) => {
      const over = h.volume > thr, x0 = pl + i * bw + bw * 0.2;
      svg("rect", { x: x0, y: y(h.volume), width: bw * 0.6, height: Math.max(0, y(0) - y(h.volume)), rx: 3, fill: over ? "#5B4CF5" : "#C7C3FA" }, s);
      if (over) txt(s, x0 + bw * 0.3, y(h.volume) - 4, "▲", "axis-text hot");
      if (i % (W < 420 ? 2 : 1) === 0) txt(s, x0 + bw * 0.3, H - 8, fmtDate(h.date));
    });
    svg("line", { x1: pl, x2: W - pr, y1: y(avg), y2: y(avg), stroke: "#1E2235", "stroke-width": 1.4 }, s);
    txt(s, W - pr + 4, y(avg) + 4, "평균", "axis-text", "start");
    svg("line", { x1: pl, x2: W - pr, y1: y(thr), y2: y(thr), stroke: "#DC2626", "stroke-width": 1.4, "stroke-dasharray": "5 4" }, s);
    txt(s, W - pr + 4, y(thr) + 4, "+20%", "axis-text", "start");
  });
}

const STACK = [["danger", "위험"], ["warning", "경고"], ["caution", "주의"], ["volume", "거래량"]];
// 일별 단계별 누적 막대
export function stackedBars(container, daily, title) {
  responsive(container, W => {
    const H = 260, pl = 32, pr = 10, pt = 12, pb = 28;
    const tot = d => d.caution + d.warning + d.danger + d.volume;
    const s = root(container, W, H, title + ": " + daily.map(d => fmtDate(d.date) + " " + tot(d) + "건").join(", "));
    const max = Math.max(4, Math.ceil(Math.max.apply(null, daily.map(tot)) / 4) * 4);
    const y = v => pt + (1 - v / max) * (H - pt - pb);
    for (let i = 0; i <= 4; i++) {
      const v = max * i / 4;
      svg("line", { x1: pl, x2: W - pr, y1: y(v), y2: y(v), class: "grid-line" }, s);
      txt(s, pl - 6, y(v) + 4, String(Math.round(v)), "axis-text", "end");
    }
    const bw = (W - pl - pr) / daily.length, step = Math.ceil(daily.length / Math.floor((W - pl) / 52));
    daily.forEach((d, i) => {
      let acc = 0; const x0 = pl + i * bw + bw * 0.18;
      STACK.slice().reverse().forEach(k => {
        const v = d[k[0]]; if (!v) return;
        svg("rect", { x: x0, y: y(acc + v), width: bw * 0.64, height: y(acc) - y(acc + v), fill: STAGE_COLOR[k[0]] }, s);
        acc += v;
      });
      if (i % step === 0 || i === daily.length - 1) txt(s, x0 + bw * 0.32, H - 8, fmtDate(d.date));
    });
  });
}
export const STACK_LEGEND = STACK.slice().reverse().map(k => ({ label: k[1], color: STAGE_COLOR[k[0]] }));

// 가로 막대 [{label, value, color}]
export function hbars(container, items, title) {
  responsive(container, W => {
    const rh = 38, H = items.length * rh + 6, pl = 96, pr = 40;
    const s = root(container, W, H, title + ": " + items.map(i => i.label + " " + i.value + "건").join(", "));
    const max = Math.max.apply(null, items.map(i => i.value)) || 1;
    items.forEach((it, i) => {
      const yy = i * rh + 4, w = (W - pl - pr) * it.value / max;
      txt(s, pl - 10, yy + 21, it.label, "axis-text strong", "end");
      svg("rect", { x: pl, y: yy + 6, width: W - pl - pr, height: 18, rx: 5, fill: "#EEF0F6" }, s);
      svg("rect", { x: pl, y: yy + 6, width: Math.max(w, 2), height: 18, rx: 5, fill: it.color }, s);
      txt(s, pl + w + 8 > W - 26 ? W - 4 : pl + Math.max(w, 2) + 8, yy + 21, String(it.value), "axis-text strong", pl + w + 8 > W - 26 ? "end" : "start");
    });
  });
}

// 비율 라인 (오탐률 추이) — points [{date, value}]
export function rateLine(container, points, title, unit) {
  responsive(container, W => {
    const H = 240, pl = 36, pr = 16, pt = 22, pb = 28;
    const s = root(container, W, H, title + ": " + points.map(p => fmtDate(p.date) + " " + p.value + unit).join(", "));
    const max = Math.max(8, Math.ceil(Math.max.apply(null, points.map(p => p.value)) / 4) * 4);
    const x = i => pl + i * (W - pl - pr) / Math.max(1, points.length - 1);
    const y = v => pt + (1 - v / max) * (H - pt - pb);
    for (let i = 0; i <= 4; i++) {
      const v = max * i / 4;
      svg("line", { x1: pl, x2: W - pr, y1: y(v), y2: y(v), class: "grid-line" }, s);
      txt(s, pl - 6, y(v) + 4, Math.round(v) + unit, "axis-text", "end");
    }
    const c = points.map((p, i) => [x(i), y(p.value)]);
    const d = c.map((q, i) => (i ? "L" : "M") + q[0].toFixed(1) + " " + q[1].toFixed(1)).join(" ");
    svg("path", { d: d + " L" + c[c.length - 1][0] + " " + y(0) + " L" + c[0][0] + " " + y(0) + " Z", class: "line-area" }, s);
    svg("path", { d, class: "line-path" }, s);
    const step = Math.ceil(points.length / Math.floor((W - pl) / 52));
    points.forEach((p, i) => {
      if (points.length <= 12) svg("circle", { cx: c[i][0], cy: c[i][1], r: 3.5, class: "line-dot" }, s);
      if (i % step === 0 || i === points.length - 1) txt(s, c[i][0], H - 8, fmtDate(p.date));
    });
    const li = c.length - 1;
    svg("circle", { cx: c[li][0], cy: c[li][1], r: 5, class: "line-last" }, s);
    txt(s, Math.min(c[li][0], W - 18), c[li][1] - 10, points[li].value + unit, "axis-text strong");
  });
}
