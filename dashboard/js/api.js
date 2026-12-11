import { MOCK } from "./mock.js";

const TIMEOUT_MS = 3000;

// path 예: "/api/summary". mockKey 는 MOCK 의 키.
// mock: MOCK 의 키(문자열) 또는 값/함수
function mockOf(m) { return typeof m === "string" ? MOCK[m] : typeof m === "function" ? m() : m; }
export async function getJSON(path, mockKey) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), TIMEOUT_MS);
  try {
    const res = await fetch(path, { signal: ctrl.signal, headers: { Accept: "application/json" } });
    if (!res.ok) throw new Error("HTTP " + res.status);
    const ct = res.headers.get("content-type") || "";
    if (!ct.includes("json")) throw new Error("not json");
    return { data: await res.json(), source: "api" };
  } catch (e) {
    return { data: mockOf(mockKey), source: "mock" };
  } finally {
    clearTimeout(timer);
  }
}

export async function loadAll() {
  const [summary, markets, alerts, daily, stages, blocks] = await Promise.all([
    getJSON("/api/summary", "summary"),
    getJSON("/api/markets", "markets"),
    getJSON("/api/alerts?limit=10", "alerts"),
    getJSON("/api/alerts/daily?days=7", "daily"),
    getJSON("/api/alerts/stages", "stages"),
    getJSON("/api/blocks/active", "blocks")
  ]);
  const all = { summary, markets, alerts, daily, stages, blocks };
  const out = { isMock: false };
  for (const k of Object.keys(all)) {
    out[k] = all[k].data;
    if (all[k].source === "mock") out.isMock = true;
  }
  return out;
}

// 상태 변경 (PATCH/POST). 성공하면 true, 서버가 없거나 실패하면 false → 호출 측이 로컬 상태로만 반영
export async function mutate(method, path, body) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), TIMEOUT_MS);
  try {
    const res = await fetch(path, { method, signal: ctrl.signal, headers: { "Content-Type": "application/json", Accept: "application/json" }, body: JSON.stringify(body || {}) });
    return res.ok;
  } catch (e) { return false; } finally { clearTimeout(timer); }
}
