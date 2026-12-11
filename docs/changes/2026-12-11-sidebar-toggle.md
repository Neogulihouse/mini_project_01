# 왼쪽 사이드바 열기/닫기

커밋: 커밋 전

## 요청
| 순서 | 요청 원문 | 해석 |
|---|---|---|
| 1 | "그리고 왼쪽 사이드바에 기능들이 다 있는데 이 사이드바를 닫고 열고 할 수 있게 해줘" | 상단바 왼쪽 버튼으로 사이드바를 완전히 숨기고/다시 보이게 하고, 선택한 상태를 새로고침 후에도 유지 |

## 한눈에 보기
| 바꾼 것 | 전 | 후 |
|---|---|---|
| 사이드바 | 항상 보임 (240px / 68px 아이콘 줄 / 모바일 가로줄) | 상단바 왼쪽 햄버거 버튼으로 숨기기/보이기 |
| 닫힌 상태 | 없음 | 완전히 숨김, 본문이 전체 너비 사용, 키보드 포커스도 안 감 |
| 상태 저장 | 없음 | localStorage `sidebarClosed` ("1"/"0"), 기본은 열림 |

## 바꾼 내용

### 1. 토글 버튼 (`index.html`)
원래 코드: 사이드바에 id가 없었고, 상단바에는 인사말부터 시작해서 사이드바를 닫을 수단이 없었습니다.
```html
<aside class="sidebar">
…
<header class="topbar">
  <p class="greeting">다시 오신 걸 환영해요, 진성현님</p>
```
바꾼 코드: 사이드바에 `id="sidebar"`를 주고, 상단바 맨 앞에 ☰ 버튼을 넣었습니다.
```html
<aside class="sidebar" id="sidebar">
…
<header class="topbar">
  <button type="button" class="icon-btn" id="btn-side" aria-controls="sidebar" aria-expanded="true" aria-label="메뉴 닫기">
    <svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M4 6h16M4 12h16M4 18h16"/></svg>
  </button>
  <p class="greeting">다시 오신 걸 환영해요, 진성현님</p>
```
- 이유: 옆의 메시지·종 버튼과 같은 `icon-btn` 모양으로 맞췄습니다. `aria-controls`·`aria-expanded`로 화면 읽기 프로그램도 "어떤 메뉴를 여닫는지, 지금 열렸는지"를 알 수 있게 했습니다.

### 2. 닫힘 스타일 (`css/style.css`)
원래 코드: 사이드바는 항상 고정으로 떠 있고, 본문은 사이드바 너비만큼 왼쪽 여백을 둡니다. 화면 크기별 여백은 미디어쿼리가 바꿉니다.
```css
.sidebar { position: fixed; inset: 0 auto 0 0; width: 240px; … }
.main { margin-left: 240px; flex: 1; min-width: 0; }
@media (max-width: 1023px) { .sidebar { width: 68px; … } .main { margin-left: 68px; } }
@media (max-width: 639px)  { .sidebar { position: static; width: 100%; flex-direction: row; … } .main { margin-left: 0; } }
```
바꾼 코드: 기존 규칙은 그대로 두고 파일 맨 끝에 추가했습니다. `.app`에 `side-closed`가 붙으면 닫힙니다.
```css
.sidebar { transition: transform .2s ease, visibility 0s linear 0s; }
.main { transition: margin-left .2s ease; }
.app.side-closed .sidebar { transform: translateX(-100%); visibility: hidden; transition: transform .2s ease, visibility 0s linear .2s; }
.app.side-closed .main { margin-left: 0; }
.app.no-anim .sidebar, .app.no-anim .main { transition: none !important; }
@media (max-width: 639px) {
  .app.side-closed .sidebar { display: none; }
}
@media (prefers-reduced-motion: reduce) {
  .sidebar, .main, .app.side-closed .sidebar { transition: none; }
}
```
- **맨 끝에 `.app.side-closed .main`으로 둔 이유**: 미디어쿼리 안의 `.main { margin-left: 68px }`보다 선택자가 더 구체적이고 뒤에 있어서, 화면 크기와 상관없이 닫힘 상태의 여백 0이 이깁니다.
- **`visibility: hidden`을 같이 쓴 이유**: 화면 밖으로 밀어내기만 하면 Tab 키로 숨은 메뉴에 들어갈 수 있습니다. `visibility`는 미끄러지는 0.2초가 끝난 뒤에 적용해서 닫히는 움직임은 보입니다.
- **모바일만 `display: none`인 이유**: 639px 이하에서는 사이드바가 위쪽 가로줄(`position: static`)이라 옆으로 밀어낼 수 없습니다. 그래서 그냥 숨깁니다.
- **`prefers-reduced-motion`**: 움직임 줄이기를 켠 사용자에게는 애니메이션 없이 바로 바뀝니다.

### 3. 동작: 새 파일 `js/sidebar.js` (30줄)
원래 코드: 없음.

바꾼 코드:
```js
const KEY = "sidebarClosed";
function readSaved() { try { return localStorage.getItem(KEY) === "1"; } catch { return false; } }
function save(closed) { try { localStorage.setItem(KEY, closed ? "1" : "0"); } catch {} }

export function initSidebar() {
  const app = document.querySelector(".app");
  const btn = document.getElementById("btn-side");
  if (!app || !btn) return;
  const apply = closed => {
    app.classList.toggle("side-closed", closed);
    btn.setAttribute("aria-expanded", String(!closed));
    btn.setAttribute("aria-label", closed ? "메뉴 열기" : "메뉴 닫기");
  };
  app.classList.add("no-anim");              // 페이지를 열 때 닫혀 있던 상태가 미끄러지며 닫히지 않게
  apply(readSaved());
  requestAnimationFrame(() => requestAnimationFrame(() => app.classList.remove("no-anim")));
  btn.addEventListener("click", () => {
    const closed = !app.classList.contains("side-closed");
    apply(closed);
    save(closed);
  });
}
```
`app.js`에는 두 줄만 추가했습니다.
```js
import { initSidebar } from "./sidebar.js";
initSidebar();          // startRouter() 앞
```
- **새 파일로 분리한 이유**: `notify.js`, `router.js` 같은 기존 파일을 건드리지 않고 작게 끝내기 위해서입니다.
- **`localStorage`를 try/catch로 감싼 이유**: 시크릿 모드 등 저장이 막힌 브라우저에서도 버튼은 동작해야 합니다. 그 경우 새로고침하면 열린 상태로 돌아갑니다.

## 구현
Sonnet이 작성, Opus 설계 지시: 닫힘 상태는 `.app`의 `side-closed` 클래스, 구간별 숨김 방식(transform+visibility / 모바일 display:none), 저장 키 `sidebarClosed`, 시작 시 `no-anim`으로 애니메이션 방지, notify.js·router.js 수정 금지.

## Opus 검증
| 확인한 것 | 방법 | 결과 | 판단 근거 |
|---|---|---|---|
| 코드 범위 | `sidebar.js`와 `style.css`·`index.html`·`app.js`의 변경을 직접 읽음 | 통과 | 기존 규칙은 건드리지 않고 CSS 맨 끝에 블록을 추가함. `.app.side-closed .main`이 미디어쿼리의 `.main` 여백 규칙보다 구체적이고 뒤에 있어서 화면 크기와 상관없이 이김. `notify.js`, `router.js`는 바뀌지 않음 |
| 넓은 화면 (1400px) | 실행 중인 서버에 헤드리스 Chrome으로 접속해 ☰ 버튼을 누르고 사이드바 위치·본문 여백을 측정 | 열림: 사이드바 0~240px, 본문 여백 240px → 닫힘: 사이드바 -240px(화면 밖), 본문 여백 0px | 사이드바가 완전히 사라지고 본문이 왼쪽 끝까지 넓어짐 |
| 중간 화면 (900px, 아이콘 줄) | 같은 방법 | 열림: 68px 아이콘 줄, 본문 여백 68px → 닫힘: -68px, 본문 여백 0px | 좁은 화면 전용 여백 규칙(68px)도 닫힘 상태가 이김 |
| 모바일 (400px, 위쪽 가로줄) | 같은 방법 | 열림: 위쪽 메뉴 줄 표시 → 닫힘: 메뉴 줄 사라짐(크기 0), ☰ 버튼이 위로 올라옴 | 모바일 레이아웃에서도 닫기·열기가 됨. 캡처로 ☰ 버튼이 둘째 줄에 다른 버튼과 나란히 있고 깨지지 않는 것을 확인 |
| 닫힌 메뉴에 키보드 이동이 되는지 | 닫힌 상태에서 메뉴 링크에 포커스를 시도 | 세 화면 모두 포커스 안 됨 (열린 상태에서는 됨) | 숨긴 메뉴로 Tab 키가 들어가지 않음 |
| 버튼 안내 문구 | `aria-expanded`, `aria-label` 확인 | 열림 `true`/"메뉴 닫기", 닫힘 `false`/"메뉴 열기" | 화면 읽기 프로그램도 상태를 알 수 있음 |
| 새로고침해도 유지 | 닫은 뒤 페이지 새로고침 | 세 화면 모두 닫힌 상태 유지, 다시 누르면 열림 (`sidebarClosed` 값 1 → 0) | 요청의 "닫고 열고"가 새로고침 뒤에도 그대로 동작 |
| 문법 | `node --check` | 통과 | |

- **검증 중 찾은 문제**: 없음.
- **확인하지 못한 것**
  - 페이지를 열 때 닫힘 상태가 애니메이션 없이 바로 적용되는지는 눈으로 확인하지 못했습니다. 측정 시점(약 0.05초 뒤)에는 이미 애니메이션 차단이 끝나 있었고, 상태 자체는 맞게 적용된 것만 확인했습니다.
  - 실제 Edge·모바일 기기에서는 해 보지 않았습니다(Chrome 헤드리스만).

## 알아 둘 점
- 639px 이하에서 `.greeting`이 `order:-1`이라 토글 버튼은 둘째 줄에서 다른 버튼들과 같이 놓임.

## 아직 정하지 않은 것
