// 탭 화면용 예시 데이터 (API 실패 시 폴백). 기준 "지금" = 2026-12-10T17:39:30+09:00
import { MOCK } from "./mock.js";

const BASE = { "KRW-BTC": 62963000, "KRW-ETH": 1965000, "KRW-DOGE": 290 };
const PEOPLE = ["김석진", "조유라", "진성현"];
const iso = s => "2026-" + s + "+09:00";

// [번호, 종목, 유형, 단계, 값, 상태, 시각]
const RAW = [
  [42, "KRW-DOGE", "block", "danger", "1.42%", "open", "12-10T17:38:41"],
  [41, "KRW-DOGE", "price_up", "danger", "+21.40%", "checking", "12-10T17:37:00"],
  [40, "KRW-DOGE", "volume", "info", "+52%", "open", "12-10T17:34:20"],
  [39, "KRW-DOGE", "price_up", "warning", "+15.20%", "done", "12-10T17:31:00"],
  [38, "KRW-ETH", "price_down", "caution", "-9.01%", "checking", "12-10T17:30:00"],
  [37, "KRW-DOGE", "price_up", "caution", "+9.40%", "done", "12-10T17:12:00"],
  [36, "KRW-BTC", "volume", "info", "+27%", "false_positive", "12-10T11:20:00"],
  [35, "KRW-ETH", "volume", "info", "+31%", "done", "12-10T09:45:10"],
  [12, "KRW-DOGE", "volume", "info", "+38%", "false_positive", "12-10T00:05:12"],
  [34, "KRW-BTC", "price_up", "caution", "+8.30%", "done", "12-09T21:10:00"],
  [33, "KRW-ETH", "price_down", "caution", "-8.60%", "false_positive", "12-09T15:42:00"],
  [32, "KRW-DOGE", "price_down", "warning", "-15.80%", "done", "12-09T14:05:00"],
  [31, "KRW-DOGE", "block", "danger", "1.05%", "done", "12-09T14:11:30"],
  [30, "KRW-DOGE", "volume", "info", "+44%", "done", "12-09T13:58:00"],
  [29, "KRW-BTC", "price_down", "caution", "-8.10%", "done", "12-08T22:30:00"],
  [28, "KRW-ETH", "volume", "info", "+23%", "false_positive", "12-08T19:12:00"],
  [27, "KRW-DOGE", "price_up", "caution", "+8.90%", "done", "12-08T10:20:00"],
  [26, "KRW-DOGE", "price_up", "warning", "+16.10%", "done", "12-08T10:48:00"],
  [25, "KRW-DOGE", "price_up", "danger", "+20.70%", "done", "12-08T11:02:00"],
  [24, "KRW-DOGE", "block", "danger", "1.31%", "done", "12-08T11:06:10"],
  [23, "KRW-ETH", "price_up", "caution", "+8.40%", "false_positive", "12-08T04:15:00"],
  [22, "KRW-BTC", "volume", "info", "+35%", "done", "12-07T16:00:00"],
  [21, "KRW-ETH", "price_down", "caution", "-8.20%", "done", "12-07T09:30:00"],
  [20, "KRW-ETH", "price_down", "warning", "-15.40%", "done", "12-07T09:55:00"],
  [19, "KRW-DOGE", "price_up", "caution", "+8.70%", "done", "12-06T20:10:00"],
  [18, "KRW-DOGE", "volume", "info", "+61%", "done", "12-06T20:18:00"],
  [17, "KRW-BTC", "price_up", "caution", "+8.05%", "false_positive", "12-06T13:00:00"],
  [16, "KRW-ETH", "volume", "info", "+29%", "false_positive", "12-06T08:00:00"],
  [15, "KRW-BTC", "price_down", "caution", "-8.40%", "done", "12-06T02:30:00"],
  [14, "KRW-DOGE", "price_down", "caution", "-8.30%", "done", "12-05T18:20:00"],
  [13, "KRW-BTC", "volume", "info", "+22%", "false_positive", "12-05T09:10:00"],
  [11, "KRW-ETH", "price_up", "caution", "+8.15%", "done", "12-04T15:00:00"],
  [10, "KRW-DOGE", "volume", "info", "+41%", "done", "12-04T12:30:00"],
  [9, "KRW-BTC", "price_down", "caution", "-8.20%", "done", "12-04T07:45:00"],
  [8, "KRW-DOGE", "price_down", "caution", "-9.10%", "done", "12-04T07:50:00"]
];

function shift(t, min) { return new Date(new Date(t).getTime() + min * 60000).toISOString(); }

function ruleText(type, stage, value) {
  const r = { caution: "±8%", warning: "±15%", danger: "±20%" }[stage];
  const L = { caution: "주의", warning: "경고", danger: "위험" }[stage];
  if (type === "price_up" || type === "price_down") return "전일 종가 대비 " + value + " → " + r + " 초과 → " + L;
  if (type === "volume") return "거래량 7일 평균 대비 " + value + " → +20% 초과 → 정보";
  return "당일 누적 거래대금이 7일 평균 일거래대금의 " + value + " → 1% 이상 → 10분 차단";
}

export function buildAlerts() {
  return RAW.map(r => {
    const created = iso(r[6]);
    const num = String(r[0]).padStart(4, "0");
    const rate = (r[2] === "price_up" || r[2] === "price_down") ? parseFloat(r[4]) / 100 : 0.012;
    const prev = BASE[r[1]];
    const price = r[1] === "KRW-DOGE" && r[6].startsWith("12-10") && r[2] !== "price_up" ? 0 : Math.round(prev * (1 + rate));
    const assignee = r[5] === "open" ? null : PEOPLE[r[0] % 3];
    const history = [{ at: created, action: "알림 발생 (자동 감지)", by: "detector" }];
    if (r[5] !== "open") history.push({ at: shift(created, 4), action: "확인 시작", by: assignee });
    if (r[5] === "done") history.push({ at: shift(created, 22), action: "조치 완료", by: assignee });
    if (r[5] === "false_positive") history.push({ at: shift(created, 15), action: "오탐 종결", by: assignee });
    return {
      alert_id: "ALT-" + num, market: r[1], type: r[2], stage: r[3], value: r[4], status: r[5], created_at: created,
      detail: { prev_close: prev, price: price, rule: ruleText(r[2], r[3], r[4]) }, assignee, history
    };
  });
}

const CASE_TEXT = {
  price_up: "시세 급변(상승)", price_down: "시세 급변(하락)", volume: "거래량 급증", block: "대량 거래 차단 발동"
};
export function buildCases() {
  const alerts = buildAlerts();
  const groups = {};
  alerts.forEach(a => {
    const k = a.market + "|" + a.created_at.slice(0, 10);
    (groups[k] = groups[k] || []).push(a);
  });
  const rank = { info: 1, caution: 2, warning: 3, danger: 4 };
  const list = Object.keys(groups).map(k => groups[k]).filter(g => g.length >= 2)
    .sort((a, b) => new Date(b[0].created_at) - new Date(a[0].created_at)).slice(0, 6);
  const seeds = [
    ["investigating", "도지코인 급등 구간에서 대량 거래자 차단. 시세 조작 여부 조사 중."],
    ["investigating", "이더리움 급락과 함께 거래량 증가. 일시적 변동성 여부 확인 중."],
    ["closed", "급등 후 급락 패턴. 차단 사용자 2명 정상 해제, 추가 조치 없음."],
    ["closed", "경고 → 위험 단계로 연속 상승. 차단 발동 후 시세 안정."],
    ["closed", "소폭 급등과 거래량 증가. 오탐 판정으로 종결."],
    ["closed", "이더리움 급락 연속 알림. 시장 전반 하락으로 확인."]
  ];
  return list.map((g, i) => {
    const sorted = g.slice().sort((a, b) => new Date(a.created_at) - new Date(b.created_at));
    const top = sorted.reduce((m, a) => (rank[a.stage] > rank[m] ? a.stage : m), "info");
    return {
      case_id: "CASE-" + String(12 - i).padStart(3, "0"), market: g[0].market, top_stage: top,
      alert_ids: sorted.map(a => a.alert_id), status: seeds[i][0], assignee: PEOPLE[i % 3],
      created_at: sorted[0].created_at, summary: seeds[i][1],
      memo: i === 0 ? "차단 대상 user_1**, user_0** 거래 패턴 확인 필요." : "",
      timeline: sorted.map(a => ({ at: a.created_at, text: CASE_TEXT[a.type] + " · " + a.value, kind: a.type, alert_id: a.alert_id }))
    };
  });
}

export function buildBlockHistory() {
  const rows = [];
  const users = ["user_1**", "user_0**", "user_4**", "user_7**", "user_2**", "user_9**"];
  const mk = ["KRW-DOGE", "KRW-DOGE", "KRW-ETH", "KRW-DOGE", "KRW-BTC", "KRW-DOGE"];
  let t = new Date("2026-12-10T16:20:00+09:00").getTime();
  for (let i = 0; i < 20; i++) {
    const start = new Date(t);
    const manual = i % 7 === 3;
    const end = new Date(t + (manual ? 4 + i % 3 : 10) * 60000);
    rows.push({
      user: users[i % 6] + (i > 5 ? "" : ""), market: mk[(i * 5) % 6], ratio_pct: Math.round((1.0 + ((i * 37) % 55) / 100) * 100) / 100,
      blocked_at: start.toISOString(), released_at: end.toISOString(), reason: manual ? "manual" : "auto"
    });
    t -= (i % 3 === 0 ? 31 : 97) * 60000 * (1 + (i % 4));
  }
  return rows;
}

export function buildHistory(market) {
  const dates = ["2026-12-04", "2026-12-05", "2026-12-06", "2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10"];
  const D = {
    "KRW-BTC": { c: [61200000, 61900000, 60800000, 62400000, 63100000, 62963000, 64258000], v: [2100, 2300, 2650, 2200, 2480, 2350, 3100] },
    "KRW-ETH": { c: [1950000, 1990000, 2010000, 1930000, 1970000, 1965000, 1788000], v: [21000, 19500, 22800, 25100, 20300, 21800, 27400] },
    "KRW-DOGE": { c: [270, 266, 289, 285, 345, 290, 0], v: [410e6, 380e6, 520e6, 400e6, 980e6, 720e6, 1150e6] }
  }[market];
  const first = D.c[0] * 0.995;
  return dates.map((d, i) => {
    const close = D.c[i], open = i ? D.c[i - 1] : Math.round(first);
    const ok = close > 0;
    const hi = ok ? Math.round(Math.max(open, close) * 1.012) : 0, lo = ok ? Math.round(Math.min(open, close) * 0.988) : 0;
    return { date: d, open: ok ? open : 0, close, high: hi, low: lo, volume: D.v[i], trade_value: ok ? Math.round(D.v[i] * (open + close) / 2) : 0 };
  });
}

function rng(seed) { let s = seed; return () => { s = (s * 1664525 + 1013904223) % 4294967296; return s / 4294967296; }; }
export function buildStats(days) {
  const alerts = buildAlerts();
  const rnd = rng(7 + days);
  const out = [];
  const end = new Date("2026-12-10T00:00:00Z");
  for (let i = days - 1; i >= 0; i--) {
    const d = new Date(end.getTime() - i * 86400000).toISOString().slice(0, 10);
    const day = alerts.filter(a => a.created_at.slice(0, 10) === d);
    if (i < 7) {
      out.push({ date: d, caution: day.filter(a => a.stage === "caution").length, warning: day.filter(a => a.stage === "warning").length,
        danger: day.filter(a => a.stage === "danger").length, volume: day.filter(a => a.type === "volume").length });
    } else {
      out.push({ date: d, caution: Math.floor(rnd() * 5), warning: Math.floor(rnd() * 3), danger: Math.floor(rnd() * 2), volume: Math.floor(rnd() * 3) });
    }
  }
  const total = out.reduce((s, d) => s + d.caution + d.warning + d.danger + d.volume, 0);
  const scale = days === 7 ? 1 : total / 35;
  const fp = out.map((d, i) => ({ date: d.date, rate: Math.round(Math.max(4, Math.min(32, 17 + Math.sin(i / 2.2) * 8 + (rnd() - 0.5) * 8 - i * 0.05))) }));
  return {
    kpi: { total_alerts: total, total_delta_pct: days === 7 ? 40 : 12, fp_rate: days === 7 ? 16 : 14, fp_delta_pp: days === 7 ? -4 : -2,
      avg_handle_min: days === 7 ? 18 : 21, avg_handle_delta_min: days === 7 ? -3 : -1, sla_rate: days === 7 ? 94 : 92, sla_target: 95 },
    daily: out,
    by_type: { price_up: Math.round(11 * scale), price_down: Math.round(9 * scale), volume: Math.round(10 * scale), block: Math.round(5 * scale) },
    by_market: { "KRW-BTC": Math.round(7 * scale), "KRW-ETH": Math.round(9 * scale), "KRW-DOGE": Math.round(19 * scale) },
    fp_trend: fp
  };
}

export function buildInfra() {
  const t = "2026-12-10T17:39:";
  return {
    services: [
      { key: "dashboard", name: "dashboard (nginx)", role: "정적 화면 · API 프록시", status: "ok", latency_ms: 4, version: "v1.3.0", checked_at: t + "26+09:00" },
      { key: "detector", name: "detector (FastAPI)", role: "이상 감지 · REST API", status: "ok", latency_ms: 38, version: "v0.9.4", checked_at: t + "26+09:00" },
      { key: "db", name: "DB", role: "알림 · 사건 저장소", status: "slow", latency_ms: 142, version: "PostgreSQL 16.4", checked_at: t + "27+09:00" },
      { key: "collector", name: "수집 CronJob", role: "빗썸 시세 수집 (1분 주기)", status: "ok", latency_ms: 910, version: "v0.9.4", checked_at: t + "01+09:00" }
    ],
    collector: { source: "빗썸 Public API", last_collected_at: "2026-12-10T17:39:01+09:00", success_rate_24h: 99.4, next_run_at: "2026-12-10T17:40:00+09:00" },
    hpa: { current: 2, min: 2, max: 6, cpu_pct: 47, target_pct: 60 },
    pods: [
      { name: "detector-6d9f7c8b5-4kq2x", node: "i-0a1b2c3d", status: "Running", restarts: 0, cpu_m: 212, mem_mi: 288 },
      { name: "detector-6d9f7c8b5-m8zr7", node: "i-0e4f5a6b", status: "Running", restarts: 1, cpu_m: 187, mem_mi: 301 },
      { name: "dashboard-7c5b9d4f6-9wlt2", node: "i-0a1b2c3d", status: "Running", restarts: 0, cpu_m: 6, mem_mi: 14 },
      { name: "postgres-0", node: "i-0e4f5a6b", status: "Running", restarts: 0, cpu_m: 94, mem_mi: 512 },
      { name: "collector-29412339-xk7vd", node: "i-0a1b2c3d", status: "Succeeded", restarts: 0, cpu_m: 0, mem_mi: 0 }
    ],
    platform: { region: "AWS 시드니 (ap-southeast-2)", cluster: "EKS Auto Mode", deploy: "GitHub Actions + ArgoCD", last_sync_at: "2026-12-10T16:52:10+09:00", sync_status: "Synced" }
  };
}

export const MOCK_DASH = MOCK;
