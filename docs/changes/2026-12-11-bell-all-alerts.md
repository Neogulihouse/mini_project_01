# 종 아이콘에 모든 알림 표시, 메시지 버튼·차단 규칙 카드 삭제

커밋: 커밋 전

## 요청
| 순서 | 요청 원문 | 해석 |
|---|---|---|
| 1 | "그런거 그냥 종에 다 하게 하고 메시지 버튼은 지워 / 차단 관리에 차단 규칙 지워" | (A) 종 아이콘과 사이드바 알림 배지가 차단뿐 아니라 모든 알림(급등락·거래량·차단)을 다루게 한다. (B) 상단 메시지 버튼을 지운다. (C) 차단 관리 화면의 "차단 규칙" 카드를 지운다. |

## 한눈에 보기
| 바꾼 것 | 전 | 후 |
|---|---|---|
| 종·배지·토스트 대상 | 차단 알림만 | 모든 알림 |
| 상단 메시지 버튼 | 있음 (누르면 "새 메시지가 없어요") | 없음 |
| 차단 관리의 차단 규칙 카드 | 있음 | 없음 (기준 값은 설정 화면에 그대로) |

## 바꾼 내용
### 1. 종 알림을 모든 유형으로 (`dashboard/js/notify.js`)
원래 코드: 차단 알림만 조회하고 문구도 차단 문구로 고정돼 있었다.
```js
const KEY = "lastSeenBlockAlertId";
const r = await getJSON("/api/alerts?type=block&limit=10", () => []);
li.appendChild(el("div", "bell-msg", x.a.user + "의 거래가 차단되었습니다."));
fresh.forEach(x => toast(x.a.user + "의 거래가 차단되었습니다.", "warn"));
```
바꾼 코드: 유형 필터를 없애고, 유형별 문구를 만드는 `msgOf`를 패널과 토스트가 함께 쓴다. 차단·위험 단계는 경고색 토스트, 나머지는 기본 토스트.
```js
const KEY = "lastSeenAlertId";
function msgOf(a) {
  if (a.type === "block") return a.user + "의 거래가 차단되었습니다.";
  const name = MARKET_NAME[a.market] || a.market;
  if (a.type === "volume") return name + " 거래량 급증 " + a.value;
  return name + " " + (TYPE[a.type] || a.type) + " " + (STAGE[a.stage] || a.stage) + " " + a.value;
}
const r = await getJSON("/api/alerts?limit=10", () => []);
li.appendChild(el("div", "bell-msg", msgOf(x.a)));
fresh.forEach(x => (x.a.type === "block" || x.a.stage === "danger") ? toast(msgOf(x.a), "warn") : toast(msgOf(x.a)));
```
- 이렇게 한 이유: 3차 회의록(docs/meetings/meeting3_261209.ipynb)에 급등락 도달 시 "대시보드에 팝업·메시지 형태로 알림 표시"로 되어 있어, 차단만 따로 보여 줄 이유가 없다. 종 하나로 통합했다. 알림 번호(ALT-xxxx)는 한 테이블에서 유형 구분 없이 매겨지므로 "마지막으로 본 번호"를 한 값으로 쓰고, 저장 키 이름을 `lastSeenAlertId`로 바꿨다(옛 키 값은 쓰지 않는다). 예: "비트코인 시세 급락 경고 -15.48%", "도지코인 거래량 급증 +38.00%".

### 2. 메시지 버튼 삭제 (`dashboard/index.html`, `dashboard/js/app.js`)
원래 코드: 누르면 "새 메시지가 없어요"만 띄우는 버튼.
```js
document.getElementById("btn-msg").addEventListener("click", () => toast("새 메시지가 없어요"));
```
```html
<button type="button" class="icon-btn" aria-label="메시지" id="btn-msg">...</button>
```
바꾼 코드: 버튼과 클릭 처리 줄을 모두 지웠다 (`toast` import는 로그아웃에서 쓰므로 유지).
```js
// (삭제됨)
```
- 이렇게 한 이유: 알림은 종 하나로 모으기로 했고, 메시지 버튼은 동작이 없는 자리 표시였다.

### 3. 차단 규칙 카드 삭제 (`dashboard/js/views/blocks.js`, `dashboard/css/style.css`)
원래 코드: 차단 관리 맨 위에 규칙 설명 카드가 있었다.
```js
const rule = card();
rule.classList.add("rule-card");
...
append(root, rule, kpis, ac, hc);
```
바꾼 코드: 카드를 만드는 코드와 쓰이지 않게 된 CSS(`.rule-card`, `.rule-head`, `.rule-text`)를 지웠다.
```js
append(root, kpis, ac, hc);
```
- 이렇게 한 이유: 요청에 따라 지웠다. 기준 값은 설정 화면의 "판정 기준 값" 카드에 그대로 있다. 도움말에는 이 카드를 설명한 문구가 없어 고치지 않았다.

## 구현
Sonnet 작성, Opus 설계 지시: 조회 주소에서 `type=block` 제거, `msgOf`로 유형별 문구 통일, 저장 키 이름 변경(최대 번호보다 크면 0으로 보는 초기화 로직은 유지), 메시지 버튼과 차단 규칙 카드 및 전용 CSS 삭제.

## Opus 검증
| 확인한 것 | 방법 | 결과 | 판단 근거 |
|---|---|---|---|
| 코드 범위 | `notify.js`, `blocks.js`, `app.js`, `index.html`, `style.css` 변경을 직접 읽음 | 통과 | 조회 주소에서 `type=block`만 빠졌고, 배지·점·패널·겹침 방지·읽음 처리 로직은 그대로임. `blocks.js`는 카드 생성 코드와 `append`의 `rule`만 빠짐 |
| 세 종류 알림이 모두 잡히는지 | 대시보드를 연 상태에서 DB에 테스트 알림을 넣음: 급락 경고(BTC), 거래량 급증(DOGE), 급등 위험(ETH), 2.5초 뒤 차단(user_007) | 배지 `4`, 빨간 점 표시 | 차단만이 아니라 모든 유형을 셈 |
| 알림 문장 | 종 패널 글자 읽기 + 화면 캡처 | "비트코인 시세 급락 경고 -15.48%", "도지코인 거래량 급증 +38.00%", "이더리움 시세 급등 위험 +21.40%", "user_007의 거래가 차단되었습니다." | 종목 이름·유형·단계·값이 한 줄로 읽힘. 차단 문장은 CLAUDE.md 규칙 그대로 |
| 토스트 색 | 새로 생긴 토스트의 class 기록 | 급락 경고·거래량 급증은 기본, 급등 위험·차단은 `warn`(노란 테두리) | 위험 단계와 차단만 눈에 띄게 하라는 설계대로 |
| 메시지 버튼 | 상단바 버튼 목록 확인 | `btn-side`(☰), `btn-bell`(종)만 남음 | 메시지 버튼이 사라짐 |
| 차단 규칙 카드 | 차단 관리 화면의 카드 제목 목록과 글자 검색, 화면 캡처 | "진행 중 차단", "차단 이력"만 있고 "차단 규칙" 글자 없음 | 카드가 지워짐. 판정 기준은 설정 화면 "판정 기준 값"과 화면 아래 각주에 남아 있음 |
| 문법 | `node --check` | 통과 | |

- **테스트 데이터 정리**: 넣었던 테스트 알림 4건은 확인 뒤 지우고, 알림 번호도 1부터로 되돌렸습니다.
- **검증 중 찾은 문제**: 없음.
- **확인하지 못한 것**: 한 번에 새 알림이 4건 이상 생길 때 토스트가 3개까지만 뜨는지는 직접 만들어 보지 않았습니다(코드로만 확인).

## 알아 둘 점
- 알림이 많은 날은 종 배지 숫자가 크게 늘 수 있다 (최근 10건 기준으로 센다).

## 아직 정하지 않은 것
- 없음
