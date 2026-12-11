# 사이드바 아이콘 말풍선

커밋: 커밋 전

## 요청
| 순서 | 요청 원문 | 해석 |
|---|---|---|
| 1 | "그리고 사이드바 아이콘 마우스 그냥 가져다 놓고 있으면 무슨 기능인지 대시보드면 대시보드 차단관리면 차단관리라고 말풍선 처럼 뜨면 좋겠어" | 글자가 숨는 아이콘 메뉴(≤1023px)·모바일에서만 말풍선으로 메뉴 이름을 보여 준다. 넓은 화면은 글자가 이미 보여서 생략한다. |

## 한눈에 보기
| 바꾼 것 | 전 | 후 |
|---|---|---|
| 아이콘 모드에서 메뉴 이름 | 알 수 없음 (글자 숨김) | 마우스를 올리거나 키보드로 포커스하면 말풍선 표시 |
| 스크린리더 | 숨은 글자(display:none)는 읽지 않음 | 메뉴 링크에 aria-label 부여 (알림 제외) |

## 바꾼 내용
### 1. 말풍선 모듈 추가 (`dashboard/js/tooltip.js`)
원래 코드: 없음
바꾼 코드: 말풍선 1개를 body에 붙이고, 글자가 숨은 상태일 때만 항목 옆(모바일은 아래)에 띄운다.
```js
const label = item.querySelector(".nav-label");
if (!label || getComputedStyle(label).display !== "none") return hide();
tip.textContent = label.textContent.trim();
const below = window.matchMedia("(max-width: 639px)").matches;
const r = item.getBoundingClientRect();
const t = tip.getBoundingClientRect();
left = below ? r.left + r.width / 2 - t.width / 2 : r.right + GAP;
top  = below ? r.bottom + GAP : r.top + r.height / 2 - t.height / 2;
// 화면 안으로 8px 여백 두고 보정
tip.style.left = Math.max(MARGIN, Math.min(left, maxL)) + "px";
```
- 이렇게 한 이유: 사이드바가 `overflow-y:auto`라 안쪽 CSS 말풍선은 잘린다. 그래서 `position:fixed` 요소 하나를 body에 둔다.

### 2. 연결 (`dashboard/js/app.js`)
원래 코드: 말풍선 초기화 없음
```js
initSidebar();
```
바꾼 코드: 사이드바 초기화 바로 다음에 호출
```js
initSidebar();
initSidebarTooltips();
```
- 이렇게 한 이유: 사이드바가 만들어진 뒤 이벤트를 붙이기 위해.

### 3. 말풍선 모양 (`dashboard/css/style.css`)
원래 코드: 없음 (`.side-tip` 스타일 없음)
바꾼 코드: 토스트와 같은 어두운 색, 화살표(::before), 0.12초 페이드, 모션 줄이기 설정이면 전환 없음
```css
.side-tip { position: fixed; z-index: 40; pointer-events: none; opacity: 0; transition: opacity .12s; background: #1E2235; color: #fff; border-radius: 8px; font-size: 12px; font-weight: 600; }
.side-tip.show { opacity: 1; }
.side-tip.below::before { /* 위쪽 화살표 */ }
```
- 이렇게 한 이유: z-index 40은 사이드바(10)·상단바(5)보다 위, 알림 패널(50)·토스트(60)보다 아래.

## 구현
Sonnet 작성, Opus 설계 지시: 글자가 숨은 때만 표시(getComputedStyle 확인), body에 fixed 요소 1개, 이벤트 위임(mouseover/focusin), 클릭·스크롤·리사이즈·Esc·사이드바 닫힘 시 숨김, 알림(배지) 항목은 aria-label을 달지 않음, 말풍선은 aria-hidden.

## Opus 검증
| 확인한 것 | 방법 | 결과 | 판단 근거 |
|---|---|---|---|
| 코드 범위 | `tooltip.js`, `style.css` 추가분, `app.js` 두 줄을 직접 읽음 | 통과 | 말풍선이 `body`에 붙어 사이드바의 `overflow`에 잘리지 않음. `pointer-events: none`이라 클릭을 가로채지 않음. 서버 값이 아닌 메뉴 글자만 `textContent`로 넣음. `notify.js`·`router.js`·`sidebar.js`는 바뀌지 않음 |
| 넓은 화면 (1400px) | 실행 중인 서버에 헤드리스 Chrome으로 접속해, "대시보드"·"차단 관리" 아이콘 가운데로 실제 마우스 이동 이벤트를 보냄 | 말풍선 안 뜸 | 아이콘 옆에 글자가 이미 보이는 화면이라 의도대로 생략됨 |
| 아이콘 메뉴 (900px) | 같은 방법 | "대시보드", "차단 관리" 말풍선이 아이콘 오른쪽(아이콘 끝 60px → 말풍선 시작 70px)에 세로 가운데로 뜸 | 요청한 "마우스를 올리면 무슨 기능인지 말풍선" 그대로. 캡처에서 화살표가 아이콘을 가리키는 것도 확인 |
| 모바일 (400px, 위쪽 메뉴줄) | 같은 방법 | 말풍선이 아이콘 아래(아이콘 끝 48px → 58px)에 가운데로, 위를 가리키는 화살표와 함께 뜸 | 가로줄 메뉴에서는 오른쪽이 아니라 아래가 맞음. 캡처에서 화면 밖으로 안 나가는 것 확인 |
| 마우스를 치우면 | 화면 빈 곳으로 마우스 이동 | 세 화면 모두 사라짐 | |
| 키보드 | "통계" 메뉴에 포커스 | "통계" 말풍선이 뜸 | 마우스 없이 Tab으로 이동해도 무슨 메뉴인지 보임 |
| 사이드바를 닫았을 때 | ☰로 닫고 원래 아이콘 자리에 마우스 이동 | 안 뜸 | 숨은 메뉴의 말풍선이 떠 있지 않음 |
| 화면 읽기용 이름 | 메뉴 링크의 `aria-label` 확인 | 알림을 뺀 9개에 메뉴 이름이 붙음 | 아이콘만 보이는 화면에서는 글자가 `display: none`이라 화면 읽기 프로그램이 이름을 못 읽었는데, 이제 읽음 |
| 문법 | `node --check` | 통과 | |

- **검증 중 찾은 문제**: 없음.
- **확인하지 못한 것**
  - 실제 터치 기기(휴대폰)에서 눌렀을 때 말풍선이 잠깐 떴다 사라지는지는 해 보지 않았습니다. 클릭하면 숨기도록 되어 있습니다.
  - "알림" 메뉴는 화면 읽기 프로그램이 아이콘만 보이는 화면에서 이름을 못 읽는 상태가 그대로입니다(이번 변경 전에도 같았음). 아래 "알아 둘 점" 참고.

## 알아 둘 점
- 알림 항목은 배지(`.nav-badge`)의 자체 aria-label을 덮어쓰지 않으려고 aria-label을 달지 않았다. 그래서 아이콘 모드에서 스크린리더가 "알림" 글자를 못 읽을 수 있다.
## 아직 정하지 않은 것
- 없음
