import { el, append, card, select, field, btn, toast, getSettings, saveSettings, MARKETS, MARKET_NAME } from "../ui.js";

export function mount(root) {
  const s = getSettings();
  const c1 = card("표시");
  const form = el("form", "form");
  form.addEventListener("submit", e => e.preventDefault());
  const refresh = select([{ value: "15", label: "15초" }, { value: "30", label: "30초" }, { value: "60", label: "60초" }, { value: "0", label: "끔" }], String(s.refresh), () => {}, "자동 새로고침 주기");
  const defM = select(MARKETS.map(m => ({ value: m, label: (MARKET_NAME[m] || "") + " (" + m + ")" })), s.defaultMarket, () => {}, "기본 종목");
  function toggle(label, desc, on) {
    const row = el("div", "toggle-row");
    const t = el("div"); t.appendChild(el("div", "t-label", label)); t.appendChild(el("div", "muted", desc));
    const b = el("button", "switch" + (on ? " on" : ""), null, { type: "button", role: "switch", "aria-checked": String(on), "aria-label": label });
    b.appendChild(el("span", "knob"));
    b.addEventListener("click", () => { const v = b.getAttribute("aria-checked") !== "true"; b.setAttribute("aria-checked", String(v)); b.classList.toggle("on", v); });
    return { row: append(row, t, b), get: () => b.getAttribute("aria-checked") === "true" };
  }
  const snd = toggle("알림 소리", "새 위험 알림이 오면 소리로 알려요 (화면 설정만 저장돼요)", s.sound);
  const ntf = toggle("브라우저 알림", "탭이 숨겨져 있어도 알려요 (화면 설정만 저장돼요)", s.notify);
  const save = btn("저장", "primary", () => {
    const ok = saveSettings({ refresh: Number(refresh.value), defaultMarket: defM.value, sound: snd.get(), notify: ntf.get() });
    toast(ok ? "설정을 저장했어요" : "저장소를 쓸 수 없어 이번 접속에서만 적용돼요", ok ? "ok" : "warn");
  });
  append(form, field("자동 새로고침 주기", refresh), field("기본 종목 (종목 시세 화면)", defM), snd.row, ntf.row, append(el("div", "btn-row"), save));
  c1.appendChild(form);

  const c2 = card("판정 기준 값", "읽기 전용");
  const g = el("div", "kv-grid");
  [["주의", "전일 종가 대비 ±8%"], ["경고", "전일 종가 대비 ±15%"], ["위험", "전일 종가 대비 ±20%"], ["거래량 급증", "7일 평균 대비 +20%"], ["차단 거래대금", "7일 평균 일거래대금의 1%"], ["차단 시간", "10분"]].forEach(([k, v]) => {
    const r = el("div", "kv"); r.appendChild(el("span", "k", k)); r.appendChild(el("span", "v", v)); g.appendChild(r);
  });
  c2.appendChild(g);
  c2.appendChild(el("p", "notice", "기준 변경은 백엔드 설정에서 해 주세요. 이 화면에서는 바꿀 수 없어요."));

  const c3 = card("계정");
  const acc = el("div", "account");
  acc.appendChild(el("span", "avatar big", "진"));
  const b = el("div"); b.appendChild(el("div", "acc-name", "진성현")); b.appendChild(el("div", "muted", "대시보드 담당"));
  acc.appendChild(b);
  c3.appendChild(acc);
  c3.appendChild(el("p", "muted note", "계정 정보는 표시만 해요."));
  append(root, append(el("div", "chart-row even"), c1, append(el("div", "stack"), c2, c3)));
  return {};
}
