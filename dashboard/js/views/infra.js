import { getJSON } from "../api.js";
import { buildInfra } from "../mock-extra.js";
import { el, clear, append, chip, fmtTimeSec, fmtTime, card, table, td, tdNode, loading } from "../ui.js";

const SVC = { ok: ["done", "정상"], slow: ["checking", "지연"], down: ["open", "장애"] };

function kv(k, v) { const r = el("div", "kv"); r.appendChild(el("span", "k", k)); r.appendChild(el("span", "v", v)); return r; }

export async function mount(root, ctx) {
  let alive = true;
  const svcRow = el("section", "svc-row", null, { "aria-label": "서비스 상태" });
  const mid = el("div", "chart-row even");
  const col = card("수집 상태"), hpa = card("HPA · detector 오토스케일");
  append(mid, col, hpa);
  const pc = card("노드 · 파드");
  const pt = table([{ label: "파드" }, { label: "노드" }, { label: "상태" }, { label: "재시작", cls: "num" }, { label: "CPU", cls: "num" }, { label: "메모리", cls: "num" }], "파드 목록");
  pc.appendChild(pt.wrap);
  const plat = card("플랫폼 · 배포");
  append(root, svcRow, mid, pc, plat);
  svcRow.appendChild(loading());

  function draw(d) {
    clear(svcRow);
    d.services.forEach(s => {
      const c = el("article", "svc card " + s.status);
      const top = el("div", "svc-top");
      top.appendChild(el("span", "svc-name", s.name));
      const m = SVC[s.status] || SVC.down;
      top.appendChild(chip(m[0], m[1]));
      c.appendChild(top);
      c.appendChild(el("p", "muted svc-role", s.role));
      append(c, kv("응답시간", s.latency_ms >= 1000 ? (s.latency_ms / 1000).toFixed(1) + "초" : s.latency_ms + "ms"), kv("버전", s.version), kv("마지막 확인", fmtTimeSec(s.checked_at)));
      svcRow.appendChild(c);
    });

    clear(col); col.appendChild(el("h2", "card-title", "수집 상태"));
    const k = d.collector;
    append(col, kv("데이터 출처", k.source), kv("마지막 수집", fmtTimeSec(k.last_collected_at)), kv("성공률 (24시간)", k.success_rate_24h + "%"), kv("다음 실행", fmtTimeSec(k.next_run_at)));
    const meter = el("div", "meter", null, { role: "img", "aria-label": "24시간 수집 성공률 " + k.success_rate_24h + "%" });
    const fill = el("div", "meter-fill"); fill.style.width = k.success_rate_24h + "%"; meter.appendChild(fill);
    col.appendChild(meter);

    clear(hpa); hpa.appendChild(el("h2", "card-title", "HPA · detector 오토스케일"));
    const h = d.hpa;
    const reps = el("div", "replicas");
    reps.appendChild(el("span", "big", String(h.current)));
    reps.appendChild(el("span", "muted", " / 최대 " + h.max + " (최소 " + h.min + ") replica"));
    hpa.appendChild(reps);
    hpa.appendChild(el("div", "gauge-label", "CPU 사용률 " + h.cpu_pct + "% · 목표 " + h.target_pct + "%"));
    const g = el("div", "gauge", null, { role: "img", "aria-label": "CPU 사용률 " + h.cpu_pct + "퍼센트, 목표 " + h.target_pct + "퍼센트" });
    const gf = el("div", "gauge-fill" + (h.cpu_pct > h.target_pct ? " over" : "")); gf.style.width = Math.min(100, h.cpu_pct) + "%";
    const gt = el("div", "gauge-target"); gt.style.left = h.target_pct + "%";
    append(g, gf, gt);
    hpa.appendChild(g);
    const desired = h.desired ?? h.current;
    const note = desired > h.current ? "목표를 넘어 replica 를 " + h.current + " → " + desired + "개로 늘리는 중이에요."
      : desired < h.current ? "부하가 줄어 replica 를 " + h.current + " → " + desired + "개로 줄이는 중이에요."
      : h.cpu_pct > h.target_pct ? (h.current >= h.max ? "목표를 넘었지만 이미 최대 replica 예요." : "목표를 넘어 replica 를 늘릴 예정이에요.")
      : "목표 이내라서 현재 replica 를 유지해요.";
    hpa.appendChild(el("p", "muted note", note));
    if (d.k8s_live === false) hpa.appendChild(el("p", "muted note", "쿠버네티스 밖에서 실행 중이라 고정값이에요."));
    if (stale) hpa.appendChild(el("p", "muted note", "서버 응답이 늦어 " + fmtTimeSec(lastOkAt) + " 값을 보여 주고 있어요."));

    clear(pt.tbody);
    d.pods.forEach(p => {
      const tr = el("tr");
      tr.appendChild(td(p.name, "strong"));
      tr.appendChild(td(p.node));
      tr.appendChild(tdNode(chip(p.status === "Running" || p.status === "Succeeded" ? "done" : "open", p.status)));
      tr.appendChild(td(String(p.restarts), "num"));
      tr.appendChild(td(p.cpu_m + "m", "num"));
      tr.appendChild(td(p.mem_mi + "Mi", "num"));
      pt.tbody.appendChild(tr);
    });

    clear(plat); plat.appendChild(el("h2", "card-title", "플랫폼 · 배포"));
    const pl = d.platform, g2 = el("div", "kv-grid");
    append(g2, kv("리전", pl.region), kv("클러스터", pl.cluster), kv("배포", pl.deploy), kv("마지막 동기화", fmtTime(pl.last_sync_at) + " · " + pl.sync_status));
    plat.appendChild(g2);
  }
  // 부하 중에는 응답이 3초를 넘겨 실패할 수 있다. 한 번이라도 실제 값을 받았으면
  // 예시 데이터로 바꾸지 않고 마지막 실제 값을 그대로 두고 "응답 지연" 표시만 한다.
  let lastOk = null, lastOkAt = null, stale = false;
  async function load() {
    const r = await getJSON("/api/infra/status", buildInfra);
    if (!alive) return;
    if (r.source === "api") {
      lastOk = r.data; lastOkAt = new Date().toISOString(); stale = false;
      ctx.setStatus(false);
      draw(r.data);
    } else if (lastOk) {
      stale = true;
      draw(lastOk);
    } else {
      ctx.setStatus(true);
      draw(r.data);
    }
  }
  await load();
  return { refresh: load, destroy() { alive = false; } };
}
