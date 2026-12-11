import { el, append, card, table, td, btn, icon } from "../ui.js";

const RULES = [
  ["주의", "caution", "전일 종가 대비 ±8% 이상", "시세 변동 감시 시작"],
  ["경고", "warning", "전일 종가 대비 ±15% 이상", "담당자 확인 필요"],
  ["위험", "danger", "전일 종가 대비 ±20% 이상", "대량 거래자 차단 작동"],
  ["거래량 급증", "info", "7일 평균 거래량 대비 +20% 이상", "정보성 알림"],
  ["대량 거래 차단", "danger", "당일 누적 거래대금이 7일 평균 일거래대금의 1% 이상 (위험 단계 종목)", "10분 차단"]
];
const TERMS = [
  ["전일 종가", "어제 마지막으로 거래된 가격이에요. 모든 등락률 판정의 기준이 돼요."],
  ["거래대금", "거래된 금액의 합계(가격 × 수량)예요. 차단 여부는 거래대금 비율로 판단해요."],
  ["오탐", "실제 문제가 아닌데 알림이 울린 경우예요. 오탐률이 낮을수록 감지 규칙이 정확해요."],
  ["SLA", "알림을 정해진 시간 안에 처리한 비율이에요. 목표는 95%예요."]
];
const FAQ = [
  ["알림이 너무 자주 울려요. 어떻게 하나요?", "기준값(±8/15/20%)은 팀 가정값이라 백엔드 설정에서 조정해요. 대시보드에서는 바꿀 수 없어요."],
  ["'예시 데이터 표시 중'은 무슨 뜻인가요?", "서버(detector)에 연결하지 못해 화면 확인용 예시 데이터를 보여주고 있다는 뜻이에요. 연결되면 자동으로 사라져요."],
  ["수동 해제하면 어떻게 되나요?", "차단된 사용자가 바로 거래할 수 있어요. 해제 이력에는 '수동 해제'로 남아요."],
  ["오탐으로 종결하면 되돌릴 수 있나요?", "알림 상세에서 상태를 다시 '확인 중' 등으로 바꿀 수 있어요. 처리 이력은 그대로 남아요."],
  ["시간은 어느 기준인가요?", "모든 시각은 한국 표준시(KST)로 표시해요."]
];
const GUIDE = [
  ["알림", "필터로 좁히고 행을 눌러 상세·처리 이력을 확인한 뒤 상태를 바꿔요."],
  ["사건", "같은 종목·같은 날의 알림 묶음이에요. 메모를 남기고 조사를 종결해요."],
  ["차단 관리", "진행 중 차단의 남은 시간을 보고, 필요하면 수동으로 해제해요."],
  ["종목 시세", "종목별 7일 가격·거래량과 기준선을 비교해요."],
  ["통계", "기간별 알림 추이, 오탐률, 처리 시간을 확인해요."],
  ["인프라 상태", "서비스·수집·오토스케일 상태를 1초마다 자동으로 확인해요."]
];
const TEAM = [["김석진", "백엔드"], ["조유라", "데이터베이스"], ["진성현", "대시보드"]];

export function mount(root) {
  const c1 = card("판정 기준");
  const t = table([{ label: "구분" }, { label: "조건" }, { label: "동작" }], "판정 기준");
  RULES.forEach(r => {
    const tr = el("tr");
    const c = el("td"); c.appendChild(el("span", "chip " + r[1], r[0])); tr.appendChild(c);
    tr.appendChild(td(r[2])); tr.appendChild(td(r[3]));
    t.tbody.appendChild(tr);
  });
  t.tbody.querySelectorAll("td").forEach(x => { x.style.whiteSpace = "normal"; });
  c1.appendChild(t.wrap);
  c1.appendChild(el("p", "notice", "이 기준은 법적 기준이 아니라 팀이 정한 가정값이에요."));

  const c2 = card("용어 설명");
  const dl = el("dl", "terms");
  TERMS.forEach(x => { dl.appendChild(el("dt", null, x[0])); dl.appendChild(el("dd", null, x[1])); });
  c2.appendChild(dl);

  const c3 = card("자주 묻는 질문");
  FAQ.forEach((f, i) => {
    const item = el("div", "faq");
    const b = el("button", "faq-q", null, { type: "button", "aria-expanded": "false", "aria-controls": "faq-" + i });
    b.appendChild(el("span", null, f[0])); b.appendChild(icon("chevron"));
    const a = el("div", "faq-a", f[1], { id: "faq-" + i, role: "region" });
    a.hidden = true;
    b.addEventListener("click", () => { const open = a.hidden; a.hidden = !open; b.setAttribute("aria-expanded", String(open)); item.classList.toggle("open", open); });
    append(item, b, a); c3.appendChild(item);
  });

  const c4 = card("화면별 사용법");
  const ul = el("ul", "guide");
  GUIDE.forEach(g => { const li = el("li"); li.appendChild(el("b", null, g[0])); li.appendChild(el("span", null, g[1])); ul.appendChild(li); });
  c4.appendChild(ul);

  const c5 = card("팀 연락처");
  const tl = el("ul", "team");
  TEAM.forEach(m => { const li = el("li"); li.appendChild(el("span", "avatar sm", m[0][0])); const b = el("div"); b.appendChild(el("b", null, m[0])); b.appendChild(el("div", "muted", m[1])); li.appendChild(b); tl.appendChild(li); });
  c5.appendChild(tl);
  c5.appendChild(el("p", "muted note", "데이터 출처: 빗썸 Public API (시세·거래량). 수집 주기는 1분이에요."));

  append(root, c1, append(el("div", "chart-row even"), c2, c4), append(el("div", "chart-row even"), c3, c5));
  return {};
}
