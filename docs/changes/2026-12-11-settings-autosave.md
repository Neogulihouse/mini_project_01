# 설정: "표시" 제목·저장 버튼 삭제, 토글을 누르면 바로 저장

커밋: 커밋 전

## 요청
| 순서 | 요청 원문 | 해석 |
|---|---|---|
| 1 | "이미지 준 곳에서 표시 없애주고 저장도 없애줘 그리고 알림 소리나 브라우저 알림을 키면 그냥 알아서 저장해서 나가도 설정된게 저장되게 해" (설정 화면 첫 카드 캡처 첨부) | 첫 카드의 제목 "표시"와 "저장" 버튼을 지운다. 알림 소리·브라우저 알림 토글은 누르는 즉시 저장해서, 다른 화면으로 나갔다 와도(새로고침해도) 켠 상태가 남게 한다 |

## 한눈에 보기
| 바꾼 것 | 전 | 후 |
|---|---|---|
| 카드 제목 | "표시" | 없음 (화면 읽기용 이름 "알림 설정"만) |
| 저장 버튼 | 있음. 안 누르고 나가면 토글 변경이 사라짐 | 없음 |
| 토글 | 누르면 화면에서만 바뀜 | 누르는 즉시 브라우저에 저장 |
| 맨 위 구분선 | 제목 아래 구분선 역할 | 제목이 없어져서 뺌 |

## 바꾼 내용

### 1. 카드 제목 삭제 (`js/views/settings.js`)
원래 코드:
```js
import { el, append, card, btn, toast, getSettings, saveSettings } from "../ui.js";
…
const c1 = card("표시");
```
바꾼 코드: 제목 없이 카드를 만들고, 화면 읽기 프로그램용 이름만 붙였습니다. 안 쓰게 된 `btn`은 import에서 뺐습니다.
```js
import { el, append, card, toast, getSettings, saveSettings } from "../ui.js";
…
const c1 = card();                       // 제목("표시") 없이
c1.setAttribute("aria-label", "알림 설정");
```
- 이렇게 한 이유: 요청대로 제목을 지웠습니다. 다만 제목이 없으면 화면 읽기 프로그램이 이 영역이 무엇인지 알 수 없어서 `aria-label`을 붙였습니다(화면에는 안 보임).

### 2. 저장 버튼 삭제, 토글을 누르면 바로 저장 (`js/views/settings.js`)
원래 코드: 토글은 화면 모양만 바꾸고, "저장" 버튼을 눌러야 두 값을 한꺼번에 저장했습니다. 저장을 안 누르고 다른 메뉴로 가면 바꾼 값이 사라졌습니다.
```js
function toggle(label, desc, on) {
  …
  b.addEventListener("click", () => { const v = b.getAttribute("aria-checked") !== "true"; b.setAttribute("aria-checked", String(v)); b.classList.toggle("on", v); });
  return { row: append(row, t, b), get: () => b.getAttribute("aria-checked") === "true" };
}
const snd = toggle("알림 소리", "…", s.sound);
const ntf = toggle("브라우저 알림", "…", s.notify);
const save = btn("저장", "primary", () => {
  const ok = saveSettings({ sound: snd.get(), notify: ntf.get() });
  toast(ok ? "설정을 저장했어요" : "저장소를 쓸 수 없어 이번 접속에서만 적용돼요", ok ? "ok" : "warn");
});
append(form, snd.row, ntf.row, append(el("div", "btn-row"), save));
```
바꾼 코드: 토글마다 저장할 이름(`sound`, `notify`)을 받고, 누르는 순간 그 값만 바꿔 저장합니다.
```js
function toggle(key, label, desc, on) {
  …
  // 누르는 즉시 저장 (저장 버튼 없음). 다른 설정값은 그대로 두고 이 값만 바꾼다
  b.addEventListener("click", () => {
    const v = b.getAttribute("aria-checked") !== "true";
    b.setAttribute("aria-checked", String(v)); b.classList.toggle("on", v);
    const ok = saveSettings(Object.assign(getSettings(), { [key]: v }));
    if (!ok) toast("저장소를 쓸 수 없어 이번 접속에서만 적용돼요", "warn");
  });
  return append(row, t, b);
}
const snd = toggle("sound", "알림 소리", "…", s.sound);
const ntf = toggle("notify", "브라우저 알림", "…", s.notify);
append(form, snd, ntf);
```
- 이렇게 한 이유
  - **이 값만 바꿔 저장**: `getSettings()`로 지금 저장된 값을 읽고 누른 토글 값만 덮어씁니다. 알림 소리를 켤 때 브라우저 알림 값이 지워지지 않습니다.
  - **성공 토스트는 안 띄움**: 토글을 누를 때마다 "저장했어요"가 뜨면 거슬립니다. 토글이 켜진 모양 자체가 결과라서, 저장이 실패할 때(시크릿 모드 등)만 알립니다.

### 3. 맨 위 구분선 제거 (`css/style.css`)
원래 코드: 토글 줄마다 위에 구분선이 있었습니다. 제목이 있을 때는 제목 아래 선처럼 보였는데, 제목이 없어지자 카드 맨 위에 선만 떠 있었습니다.
```css
.toggle-row { display: flex; …; padding: 12px 0; border-top: 1px solid var(--line); }
```
바꾼 코드: 첫 줄만 구분선과 위 여백을 뺐습니다.
```css
.toggle-row:first-child { border-top: 0; padding-top: 0; }   /* 카드 제목이 없어져서 맨 위 구분선은 뺀다 */
```
- 이렇게 한 이유: 검증 캡처에서 떠 있는 선을 발견해서 고쳤습니다(아래 검증 참고).

## 구현
요청을 Opus가 직접 분석했습니다. 수정이 작아서(설정 화면 한 파일 + CSS 한 줄) Opus가 직접 작성했습니다.

## Opus 검증
| 확인한 것 | 방법 | 결과 | 판단 근거 |
|---|---|---|---|
| 제목·저장 버튼 | 실행 중인 서버에 헤드리스 Chrome으로 설정 화면을 열고 카드 제목과 버튼 목록 확인 | 카드 제목은 "판정 기준 값", "계정"만 남음. "저장" 버튼 없음 | 요청대로 "표시"와 "저장"이 사라짐 |
| 누르면 바로 저장 | "알림 소리"를 켜고 브라우저 저장값(`wsh.settings.v1`) 확인 | `{"sound":true,"notify":false}` | 버튼 없이 누르는 순간 저장됨 |
| 나갔다 와도 유지 | 대시보드로 이동 → 페이지 새로고침 → 설정 화면으로 돌아옴 | 알림 소리 켜짐 그대로 | 요청한 "나가도 설정된 게 저장" 확인 |
| 다른 값이 안 지워지는지 | 브라우저 알림 켜기 → 알림 소리 끄기 → 새로고침 | `{"sound":false,"notify":true}`, 화면도 같음 | 한쪽 토글이 다른 쪽 값을 덮어쓰지 않음 |
| 화면 모양 | 캡처 | 처음 캡처에서 카드 맨 위에 구분선만 떠 있었음 → CSS 한 줄 추가 후 다시 캡처해서 정상 | 제목을 지우면서 생긴 부작용을 잡음 |
| 문법 | `node --check js/views/settings.js` | 통과 | |

- **검증 중 찾은 문제와 처리**: 제목이 사라져 카드 맨 위에 구분선만 남는 문제를 캡처에서 발견하고 CSS로 고쳤습니다.
- **확인하지 못한 것**: 시크릿 모드처럼 저장이 막힌 브라우저에서 경고 토스트가 뜨는지는 해 보지 않았습니다.

## 알아 둘 점
- **두 토글은 아직 실제 동작이 없습니다.** 켠 값은 저장되지만, 그 값을 읽어서 소리를 내거나 브라우저 알림을 띄우는 코드는 대시보드 어디에도 없습니다(설명 문구의 "화면 설정만 저장돼요"가 이 뜻). 이번 요청은 "저장되게"까지라 동작은 만들지 않았습니다.

## 아직 정하지 않은 것
- 알림 소리·브라우저 알림을 실제로 동작하게 만들지 (새 위험 알림이 오면 소리 재생 / 탭이 숨겨져 있을 때 브라우저 알림)
