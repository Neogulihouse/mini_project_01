# 대시보드 수정 내역: 차단 알림 실시간 표시, 1초 새로고침, 설정 정리

커밋: `5becd3b feat: 대시보드 알람 수정 및 실시간 갱신처리` (전체 변경은 `git show 5becd3b`)
기존 코드에서 무엇을 바꿨고 왜 그렇게 했는지를 정리합니다. 백엔드(`detector/`, `collector/`)는 바꾸지 않았고, `dashboard/` 화면 코드만 수정했습니다.

## 요청
| 순서 | 요청 원문 | 해석 |
|---|---|---|
| 1 | "알람도 종 위에 고정값으로 놔두지 말고 이상 거래탐지에 걸리면 추가 되면서 알려주도록 하고 오른쪽 위에 프로필 왼쪽에 있는 알림도 알림 내용을 단순하게만 알려주도록 변경해" | 사이드바 "알림" 배지의 고정 숫자 5를 실제 차단 알림 수로 바꾸고, 새 차단이 생기면 알려 준다. 상단 종 아이콘을 누르면 차단 내용을 한 줄씩 짧게 보여 준다. |
| 2 | "자동 새로고침 주기가 있는데 그거 그냥 계속 실시간 수정하게 해주고 기본 종목 설정창도 굳이 필요하나? 대시보드 화면에서는 3가지 다 보여주는데?" | 새로고침 주기 설정을 없애고 항상 자동 새로고침되게 한다. 기본 종목 설정을 없앤다. (처음에는 5초로 구현) |
| 3 | "5초말고 1초로 해죠" | 새로고침 간격을 1초로 바꾼다. 종 아이콘 확인도 같이 1초로 바꾼다. |

## 한눈에 보기

| 바꾼 것 | 전 | 후 |
|---|---|---|
| 사이드바 "알림" 배지 | 숫자 `5` 고정 | 확인 안 한 차단 알림 수. 0건이면 숨김 |
| 상단 종 아이콘 | 빨간 점만 항상 표시. 눌러도 반응 없음 | 확인 안 한 차단 알림이 있을 때만 점 표시. 누르면 차단 목록 패널이 열림 |
| 새 차단 발생 | 화면에 알림 없음 | 화면 오른쪽 아래에 "user_007의 거래가 차단되었습니다." 토스트 |
| 화면 새로고침 | 설정에서 15/30/60초/끔 중 선택 (기본 30초) | 항상 1초. 입력 중이면 잠시 멈춤 |
| 설정 화면 | 새로고침 주기, 기본 종목 선택 있음 | 두 항목 삭제, 안내 문구 추가 |
| 대시보드 시세 카드 | 전체 새로고침과 별도로 1초 타이머가 시세만 다시 불러옴 | 별도 타이머 삭제, 1초 전체 새로고침에 포함 |

## 1. 알림 배지와 종 아이콘을 실제 차단 데이터와 연결

### 1-1. 사이드바 "알림" 배지 (`index.html`)
원래 코드: 숫자 5가 직접 적혀 있어서 알림이 0건이어도 항상 5로 보였습니다.
```html
<span class="nav-label">알림</span><span class="nav-badge" aria-label="새 알림 5건">5</span>
```
바꾼 코드: 처음에는 숨겨 두고, `notify.js`가 확인 안 한 차단 알림 수를 채웁니다.
```html
<span class="nav-label">알림</span><span class="nav-badge" id="nav-alert-badge" hidden></span>
```

### 1-2. 상단 종 아이콘 (`index.html`)
원래 코드: "5건"이 적혀 있고 빨간 점이 항상 보였습니다. 클릭하면 아무 일도 없었습니다.
```html
<button type="button" class="icon-btn" aria-label="알림 5건"><svg …/><span class="dot" aria-hidden="true"></span></button>
```
바꾼 코드: 점은 처음에 숨기고, 버튼 옆에 목록 패널을 붙였습니다.
```html
<div class="bell-wrap">
  <button type="button" class="icon-btn" id="btn-bell" aria-label="알림" aria-haspopup="dialog"
          aria-expanded="false" aria-controls="bell-panel"><svg …/><span class="dot" id="bell-dot" aria-hidden="true" hidden></span></button>
  <div class="bell-panel" id="bell-panel" role="dialog" aria-label="알림" hidden></div>
</div>
```
- 패널을 `<button>` 안에 넣지 않은 이유: 버튼 안에 목록을 넣는 건 HTML 규칙에 어긋납니다. 그래서 `div`로 감싸 나란히 두었습니다.

### 1-3. `hidden` 속성이 안 먹던 문제 (`style.css`)
원래 코드: 배지가 `display: grid`라서 HTML의 `hidden` 속성을 줘도 화면에 계속 보입니다.
```css
.nav-badge { … display: grid; place-items: center; }
```
바꾼 코드: `hidden`일 때는 확실히 숨기는 규칙을 추가했습니다. 패널 스타일(`.bell-panel`, `.bell-item` 등)도 이때 추가했습니다.
```css
.nav-badge[hidden], .dot[hidden] { display: none; }
.bell-item.unread { background: var(--red-soft); }   /* 확인 안 한 줄 강조 */
```

### 1-4. 새 파일 `js/notify.js` (138줄, 핵심만 발췌)
원래 코드: 없음. 알림 수를 세는 코드가 어디에도 없었습니다.

바꾼 코드: 차단 알림을 1초마다 가져와서, 마지막으로 확인한 번호보다 큰 것을 "확인 안 함"으로 셉니다.
```js
const r = await getJSON("/api/alerts?type=block&limit=10", () => []);   // 이미 있던 API
if (r.source === "mock" || !Array.isArray(r.data)) return;              // 실패하면 이전 상태 유지

function lastSeen() {
  const s = readSeen();                // localStorage "lastSeenBlockAlertId"
  return s > maxId ? 0 : s;            // DB를 다시 만들어 번호가 1부터 시작하면 0으로 보고 다시 셈
}
function unreadCount() { return items.filter(x => x.id > lastSeen()).length; }
```
새로 생긴 차단만 토스트로 알립니다. 처음 페이지를 열었을 때 이미 있던 차단으로는 띄우지 않습니다.
```js
const fresh = prevMax === null ? [] : list.filter(x => x.id > prevMax).reverse().slice(0, MAX_TOASTS);
fresh.forEach(x => toast(x.a.user + "의 거래가 차단되었습니다.", "warn"));
```
패널 한 줄은 문장 하나와 종목·시각만 보여 줍니다. 서버 값은 `innerHTML`을 쓰지 않고 `el()`로 넣습니다.
```js
li.appendChild(el("div", "bell-msg", x.a.user + "의 거래가 차단되었습니다."));
li.appendChild(el("div", "bell-meta", x.a.market + " · " + hm(x.a.created_at)));
```
`app.js`에서는 `import { startNotify } from "./notify.js";`와 `startNotify();` 두 줄만 추가했습니다.

### 이렇게 한 이유
- **차단 알림만 센다**: 요청이 "이상거래 탐지에 걸리면 알려 달라"였습니다. 급등락까지 세면 시세가 크게 움직이는 날 배지가 계속 올라가서 차단이 묻힙니다. (급등락도 셀지는 아래 "정하지 않은 것" 참고)
- **패널은 한 줄 문장 + 종목·시각만**: 요청이 "알림 내용을 단순하게"였습니다. 문장은 CLAUDE.md의 차단 표시 규칙("user_123의 거래가 차단되었습니다.")을 그대로 썼습니다. 상세 내용은 "알림 전체 보기"로 넘어가서 봅니다.
- **확인 여부를 브라우저에 저장**: 로그인이 없어서 사용자별로 서버에 저장할 곳이 없습니다. 브라우저에 저장하면 새로고침해도 유지되고, 백엔드는 무상태로 둘 수 있습니다(Pod를 늘려도 문제없음).
- **백엔드 수정 없음**: `/api/alerts?type=block`이 필요한 값(`user`, `market`, `created_at`)을 이미 주고 있었습니다.
- **`innerHTML` 대신 `el()`**: 사용자 이름 같은 서버 값이 HTML로 해석되지 않게(XSS 방지) 했습니다.

## 2. 화면 새로고침을 항상 1초로

### 2-1. 새로고침 타이머 (`router.js`)
원래 코드: 설정에 저장된 초(기본 30초)마다 새로고침했고, "끔"(0)이면 멈췄습니다. 입력 중이어도 그대로 새로고침했습니다.
```js
function restartPolling() {
  if (timer) clearInterval(timer);
  timer = null;
  const sec = getSettings().refresh;
  if (!sec) return;
  timer = setInterval(() => { if (!document.hidden && current && current.inst && current.inst.refresh) current.inst.refresh(); }, sec * 1000);
}
// startRouter() 안
window.addEventListener("settingschange", restartPolling);
restartPolling();
```
바꾼 코드: 1초 고정입니다. 이전 새로고침이 안 끝났거나, 입력 중이거나, 확인 창이 떠 있으면 그 회차를 건너뜁니다.
```js
const REFRESH_MS = 1000;
let refreshBusy = false;

function userIsEditing() {
  if (document.querySelector(".modal-back")) return true;                 // 확인 창
  const a = document.activeElement, view = document.getElementById("view");
  return !!(a && view && view.contains(a) && /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName));
}

function startPolling() {
  if (timer) clearInterval(timer);
  timer = setInterval(async () => {
    if (document.hidden || refreshBusy || userIsEditing() || !current || !current.inst || !current.inst.refresh) return;
    refreshBusy = true;
    try { await current.inst.refresh(); } catch (e) { console.error(e); } finally { refreshBusy = false; }
  }, REFRESH_MS);
}
// startRouter() 안: settingschange 리스너는 삭제
startPolling();
```

### 2-2. 알림 상세의 메모 보호 (`views/alerts.js`)
원래 코드: 새로고침할 때마다 상세 패널(드로어)을 다시 그렸습니다. 메모 칸에 쓰다가 커서를 밖으로 옮기면 쓰던 글이 지워졌습니다.
```js
refresh: load,
```
바꾼 코드: 주기 새로고침 중에 저장 안 한 메모가 있으면 드로어를 다시 그리지 않습니다.
```js
let polling = false;
function drawDrawer() {
  if (polling && state.openId) {
    const old = drawerHost.querySelector("textarea.memo");
    const cur = state.all.find(x => x.alert_id === state.openId);
    if (old && cur && old.dataset.alertId === cur.alert_id && old.value.trim() !== (cur.memo || "").trim()) return;
  }
  …
}
refresh: async () => { polling = true; try { await load(); } finally { polling = false; } },
```

### 2-3. 사건 화면 (`views/cases.js`)
원래 코드: 메모 칸에 커서가 있을 때만 건너뛰었습니다.
```js
refresh: async () => { if (document.activeElement && document.activeElement.tagName === "TEXTAREA") return; await load(); },
```
바꾼 코드: 확인 창이 떠 있을 때도 건너뜁니다.
```js
refresh: async () => { if (document.activeElement && document.activeElement.tagName === "TEXTAREA") return; if (document.querySelector(".modal-back")) return; await load(); },
```

### 2-4. 종 아이콘 확인도 1초, 겹침 방지 (`notify.js`)
```js
const POLL_MS = 1000;                 // 처음엔 5000으로 만들었다가 요청 3에 따라 1초로
let pollBusy = false;
async function poll() {
  if (pollBusy) return;
  pollBusy = true;
  try { await pollOnce(); } finally { pollBusy = false; }
}
```

### 이렇게 한 이유
- **1초 고정**: 요청이 "계속 실시간"이었습니다. 처음에는 5초로 잡았다가 요청 3에 따라 1초로 바꿨습니다.
- **이전 요청이 안 끝났으면 건너뜀**: 1초 간격이면 서버 응답이 느릴 때 요청이 계속 쌓입니다.
- **입력 중이면 멈춤**: 1초마다 화면을 다시 그리면 검색어나 메모를 칠 수가 없습니다. 입력이 끝나면 바로 다시 돕니다.

## 3. 대시보드 시세 카드의 별도 타이머 삭제 (`views/dashboard.js`)
원래 코드: 전체 새로고침(당시 30초)과 별개로, 시세 카드만 1초마다 다시 불러오는 타이머가 있었습니다.
```js
import { loadAll, getJSON } from "../api.js";
…
const PRICE_MS = 1000;
const priceTimer = setInterval(async () => {
  if (!alive || busy || document.hidden) return;
  const r = await getJSON("/api/markets", "markets");
  if (alive && r.source === "api") renderMarkets(markets, r.data);
}, PRICE_MS);

return { refresh, destroy() { alive = false; clearInterval(priceTimer); } };
```
바꾼 코드: 타이머를 지웠습니다.
```js
import { loadAll } from "../api.js";
…
return { refresh, destroy() { alive = false; } };
```
- 이유: 이제 전체 새로고침이 1초라서 시세 카드도 1초마다 함께 바뀝니다. 타이머를 그대로 두면 `/api/markets`가 1초에 두 번씩 호출됩니다. 시세가 바뀌는 간격은 전과 같습니다.

## 4. 설정 화면에서 "자동 새로고침 주기", "기본 종목" 삭제

### 4-1. 설정 화면 (`views/settings.js`)
원래 코드:
```js
const refresh = select([{ value: "15", label: "15초" }, { value: "30", label: "30초" }, { value: "60", label: "60초" }, { value: "0", label: "끔" }], String(s.refresh), () => {}, "자동 새로고침 주기");
const defM = select(MARKETS.map(m => ({ value: m, label: (MARKET_NAME[m] || "") + " (" + m + ")" })), s.defaultMarket, () => {}, "기본 종목");
…
const ok = saveSettings({ refresh: Number(refresh.value), defaultMarket: defM.value, sound: snd.get(), notify: ntf.get() });
append(form, field("자동 새로고침 주기", refresh), field("기본 종목 (종목 시세 화면)", defM), snd.row, ntf.row, …);
```
바꾼 코드: 두 선택 칸을 지우고 안내 문구를 넣었습니다. 알림 소리·브라우저 알림 토글은 그대로입니다.
```js
const ok = saveSettings({ sound: snd.get(), notify: ntf.get() });
append(form, snd.row, ntf.row, …);
c1.appendChild(el("p", "muted note", "화면은 1초마다 자동으로 새로고침돼요."));
```

### 4-2. 설정 기본값 (`ui.js`)
```js
// 원래
const DEFAULTS = { refresh: 30, sound: false, notify: false, defaultMarket: "KRW-BTC" };
// 바꾼 뒤
const DEFAULTS = { sound: false, notify: false };
```
브라우저에 예전 값이 남아 있어도 읽는 곳이 없어서 문제없습니다.

### 4-3. 종목 시세 화면의 첫 종목 (`views/markets.js`)
```js
// 원래: 설정의 기본 종목을 읽음
const st = getSettings();
let sel = MARKETS.includes(st.defaultMarket) ? st.defaultMarket : MARKETS[0];
// 바꾼 뒤: 항상 첫 종목(비트코인). 탭으로 바꾸는 건 그대로
let sel = MARKETS[0];
```

### 4-4. 도움말 문구 (`views/help.js`)
```js
// 원래
["인프라 상태", "서비스·수집·오토스케일 상태를 30초마다 확인해요."]
// 바꾼 뒤
["인프라 상태", "서비스·수집·오토스케일 상태를 1초마다 자동으로 확인해요."]
```

### 이렇게 한 이유
- **새로고침 주기**: 항상 1초로 고정했으니 고를 필요가 없습니다.
- **기본 종목**: 대시보드 첫 화면이 이미 3종목을 모두 보여 줍니다. 종목 시세 화면에서도 탭 한 번이면 바꿀 수 있어서 따로 설정할 이유가 없다고 판단했습니다.

## 구현

Opus가 먼저 기존 코드를 읽고 설계한 뒤, 코드 작성은 Sonnet에 두 번 나눠 맡겼습니다.

- **1차 (요청 1)**: 기존 `GET /api/alerts?type=block`이 차단 알림에 필요한 값(`user`, `market`, `created_at`)을 이미 주는 것을 확인했습니다. 그래서 "백엔드는 건드리지 말고 화면만 고칠 것"을 조건으로 넘겼습니다.
  - 지시한 것: 새 파일 `notify.js`, 확인 여부를 `localStorage`에 저장하는 방식, DB 초기화로 번호가 다시 시작될 때의 처리, 버튼 안에 패널을 넣지 말 것, `innerHTML` 금지, `hidden` 속성이 CSS에 덮이는 문제
- **2차 (요청 2·3)**: 기존 `alerts.js` 메모 칸이 새로고침 때 다시 그려져 쓰던 글이 지워질 수 있다는 것을 Opus가 먼저 찾았습니다. 그래서 "입력 중이면 새로고침 건너뛰기"를 같이 지시했습니다.
  - 작업 도중 요청 3(1초)이 와서 추가로 전달했습니다. 1초 간격이면 요청이 쌓일 수 있어서 "이전 요청이 안 끝났으면 건너뛰기"를 꼭 넣으라고 했습니다.

## Opus 검증

| 확인한 것 | 방법 | 결과 | 판단 근거 |
|---|---|---|---|
| 1차 코드 논리 | `notify.js`와 `index.html`·`app.js` 변경을 직접 읽음 | 통과 | 안 읽은 수 계산, 번호 초기화 처리, 첫 조회 때 토스트 안 띄움, API 실패 시 이전 상태 유지가 지시대로 들어가 있었음 |
| 배지·점이 실제 데이터로 뜨는지 | DOGE 시세를 잠깐 위험 단계로 넣고 user_007 거래를 보내 실제 차단을 만든 뒤, 헤드리스 Chrome으로 화면 DOM 확인 | 배지 `1`, 점 표시 | 고정값이 아니라 DB의 차단 1건이 그대로 나옴 |
| 새 차단 → 배지 증가·토스트 | 브라우저를 켜 둔 채 user_008·009 차단을 추가로 만들고 DevTools로 상태 확인 | 배지 1→2→3, 토스트 "user_009의 거래가 차단되었습니다." | 처음 확인 때 토스트가 안 잡혔음 → 토스트가 3초 뒤 사라지는데 6초 뒤에 봐서 놓친 것으로 판단. 토스트가 생기는 순간을 잡도록 바꿔 다시 확인하니 정상 |
| 종 아이콘 패널 | 버튼 클릭 → 패널 글자 읽기, 화면 캡처 | 차단 3줄 + "알림 전체 보기", 안 읽은 줄 강조, 연 뒤 배지·점 사라짐, Esc로 닫힘 | 요청한 "단순하게" 형태(문장 한 줄 + 종목·시각)와 일치 |
| 2차 코드 논리 | `router.js`, `alerts.js` 변경을 직접 읽음 | 통과 | 1초 고정, 겹침 방지(`refreshBusy`), 입력 중·확인 창 건너뛰기, 메모 미저장 시 다시 그리지 않음이 들어가 있었음 |
| 1초 변경이 실제 반영됐는지 | 코드에서 `REFRESH_MS`, `POLL_MS` 값을 직접 검색 | 처음엔 `router.js`만 1초, `notify.js`는 아직 5초 | Sonnet 1차 보고에 "5초"로 적혀 있어 의심하고 확인함. 추가 지시가 반영된 뒤 다시 확인하니 둘 다 1초 |
| 1초마다 실제로 새로고침되는지 | 대시보드에서 5초 동안 API 호출 수 측정 | 6개 API 각각 5번 | 1초에 한 번씩 정확히 호출됨 |
| 입력 중 멈추는지 | 알림 화면 검색창에 커서를 두고 3초 측정 → 커서 빼고 3초 측정 | 커서 있을 때 화면 새로고침 0번(종 확인 3번만), 뺀 뒤 다시 호출됨 | 입력을 방해하지 않고, 끝나면 바로 다시 돔 |
| 설정 화면 | 화면 글자 읽기 | 두 항목 없음, 안내 문구 있음 | 요청 2와 일치 |
| 종목 시세 첫 탭 | 코드 확인 (`MARKETS[0]`, 선택 표시는 `aria-pressed`) | 비트코인 | 설정을 지워도 화면이 깨지지 않음 |
| 문법 | 바꾼 JS 파일 전부 `node --check` | 통과 | |

- **검증 중 찾은 문제와 처리**
  - 토스트 확인 방법이 잘못되어 처음에 "안 뜸"으로 보였습니다. 검증 방법을 고쳐서 정상임을 확인했습니다(코드 문제 아님).
  - 1초 변경이 `notify.js`에 늦게 반영된 것을 잡아 반영까지 확인했습니다.
- **테스트 데이터 정리**: 확인에 쓴 차단 3건, 거래, 임시 위험 단계 시세는 확인 뒤 DB에서 모두 지우고 번호도 1부터로 되돌렸습니다.
- **확인하지 못한 것**
  - 좁은 화면(모바일)에서 패널 위치
  - 실제 사람이 메모를 쓰다가 커서를 밖으로 옮긴 경우는 코드로만 확인했고, 브라우저에서 직접 해 보지는 않았습니다.

## 알아 둘 점
- **시세 숫자 간격**: 화면은 1초마다 새로 그려지지만, 시세 숫자가 실제로 바뀌는 간격은 백엔드가 시세를 얼마나 자주 갱신하느냐에 달려 있습니다.
- **요청량**: 브라우저 창 하나가 1초에 7번 정도 서버에 요청합니다. 로컬에서는 문제없지만, Locust 부하 테스트를 할 때는 화면을 열어 둔 만큼 요청이 더해집니다.
- **배지 기준이 브라우저마다 따로**: 확인 여부를 브라우저에 저장하므로, 다른 브라우저나 PC에서 열면 배지가 따로 셉니다.

## 아직 정하지 않은 것
- 배지와 종 아이콘에 **급등락 알림도 셀지**: 지금은 차단 알림만 셉니다. `notify.js`의 조회 주소(`type=block`)만 바꾸면 됩니다. → 2026-12-11 결정: [2026-12-11-bell-all-alerts.md](2026-12-11-bell-all-alerts.md)
- 상단 **메시지 아이콘**: 지금은 누르면 "새 메시지가 없어요"만 뜹니다(이번에 바꾸지 않음). → 2026-12-11 결정: [2026-12-11-bell-all-alerts.md](2026-12-11-bell-all-alerts.md)
