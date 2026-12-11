const NS = "http://www.w3.org/2000/svg";

function el(name, attrs, parent) {
  const n = document.createElementNS(NS, name);
  for (const k in attrs || {}) n.setAttribute(k, attrs[k]);
  if (parent) parent.appendChild(n);
  return n;
}

function clear(node) {
  while (node.firstChild) node.removeChild(node.firstChild);
}

// items: [{label, value, color}]
export function renderDonut(container, items, opts) {
  clear(container);
  const total = items.reduce((s, i) => s + i.value, 0);
  const size = 180, r = 68, sw = 26, c = size / 2, circ = 2 * Math.PI * r;
  const svg = el("svg", { viewBox: "0 0 " + size + " " + size, class: "donut-svg", role: "img",
    "aria-label": (opts.title || "도넛 차트") + ": " + items.map(i => i.label + " " + i.value + "건").join(", ") }, container);
  el("circle", { cx: c, cy: c, r: r, fill: "none", stroke: "#EEF0F6", "stroke-width": sw }, svg);
  let offset = 0;
  if (total > 0) {
    const gap = items.length > 1 ? 2 : 0;
    items.forEach(it => {
      const len = (it.value / total) * circ;
      el("circle", {
        cx: c, cy: c, r: r, fill: "none", stroke: it.color, "stroke-width": sw,
        "stroke-dasharray": Math.max(len - gap, 0) + " " + (circ - Math.max(len - gap, 0)),
        "stroke-dashoffset": -offset, transform: "rotate(-90 " + c + " " + c + ")"
      }, svg);
      offset += len;
    });
  }
  const t1 = el("text", { x: c, y: c + 2, "text-anchor": "middle", class: "donut-total" }, svg);
  t1.textContent = String(total);
  const t2 = el("text", { x: c, y: c + 20, "text-anchor": "middle", class: "donut-sub" }, svg);
  t2.textContent = "전체 알림";
}

// points: [{label, value}]
export function renderLine(container, points, opts) {
  clear(container);
  const W = 560, H = 240, pl = 34, pr = 22, pt = 26, pb = 30;
  const svg = el("svg", { viewBox: "0 0 " + W + " " + H, class: "line-svg", role: "img",
    "aria-label": (opts.title || "라인 차트") + ": " + points.map(p => p.label + " " + p.value + "건").join(", ") }, container);
  if (!points.length) return;
  const max = Math.max(4, Math.ceil(Math.max.apply(null, points.map(p => p.value)) / 2) * 2);
  const x = i => pl + (points.length === 1 ? 0 : i * (W - pl - pr) / (points.length - 1));
  const y = v => pt + (1 - v / max) * (H - pt - pb);
  const ticks = 4;
  for (let i = 0; i <= ticks; i++) {
    const v = max * i / ticks, yy = y(v);
    el("line", { x1: pl, x2: W - pr, y1: yy, y2: yy, class: "grid-line" }, svg);
    const t = el("text", { x: pl - 8, y: yy + 4, "text-anchor": "end", class: "axis-text" }, svg);
    t.textContent = String(Math.round(v));
  }
  const coords = points.map((p, i) => [x(i), y(p.value)]);
  const lineD = coords.map((c, i) => (i ? "L" : "M") + c[0].toFixed(1) + " " + c[1].toFixed(1)).join(" ");
  const base = y(0);
  el("path", { d: lineD + " L" + coords[coords.length - 1][0] + " " + base + " L" + coords[0][0] + " " + base + " Z", class: "line-area" }, svg);
  el("path", { d: lineD, class: "line-path" }, svg);
  points.forEach((p, i) => {
    el("circle", { cx: coords[i][0], cy: coords[i][1], r: 3.5, class: "line-dot" }, svg);
    const t = el("text", { x: coords[i][0], y: H - 8, "text-anchor": "middle", class: "axis-text" }, svg);
    t.textContent = p.label;
  });
  // 마지막 점 강조 + 툴팁
  const li = coords.length - 1, lx = coords[li][0], ly = coords[li][1];
  el("circle", { cx: lx, cy: ly, r: 9, class: "line-halo" }, svg);
  el("circle", { cx: lx, cy: ly, r: 5, class: "line-last" }, svg);
  const tw = 74, th = 26;
  const tx = Math.min(lx - tw / 2, W - tw - 2), ty = Math.max(ly - th - 14, 2);
  const g = el("g", { class: "tooltip" }, svg);
  el("rect", { x: tx, y: ty, width: tw, height: th, rx: 7 }, g);
  const tt = el("text", { x: tx + tw / 2, y: ty + 17, "text-anchor": "middle" }, g);
  tt.textContent = points[li].value + "건";
}
