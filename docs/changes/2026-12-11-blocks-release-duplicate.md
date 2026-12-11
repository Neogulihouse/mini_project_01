# 차단 관리: 수동 해제 직후 차단 이력이 2줄로 보이는 문제, 재차단이 안 보이는 문제

커밋: 커밋 전

## 요청
| 순서 | 요청 원문 | 해석 |
|---|---|---|
| 1 | "이거 왜 차단 해제한 그 당시는 2개로 뜨고 탭을 새로고침하면 정상적으로 돌아올까?" (차단 이력 캡처 2장) | 수동 해제 직후 같은 차단이 이력에 2줄로 보이는 원인을 찾는다 |
| 2 | "어 수정해줘" | 원인(화면 임시 기록과 서버 이력이 겹침)과, 같은 원인으로 생기는 재차단 미표시를 고친다 |
| 3 | "수정해줘" | 해제 직후 이력이 1초 정도 비어 보이는 것도 고친다 |

## 한눈에 보기
| 바꾼 것 | 전 | 후 |
|---|---|---|
| 해제 직후 차단 이력 | 같은 차단이 2줄 (탭 새로고침하면 1줄) | 1줄 |
| 해제한 사용자가 같은 종목에서 다시 차단됨 | 진행 중 목록에 안 보임 (탭 새로고침 전까지) | 1초 안에 보임 |
| 해제 직후 차단 이력 | 다음 새로고침(최대 1초)까지 비어 보일 수 있음 | 해제하자마자 서버 이력으로 채움 |
| 서버 저장 실패(예시 데이터 모드) | 화면에 임시로 남김 | 그대로 (임시로 남김) |

## 바꾼 내용

### 1. 해제할 때 임시 기록은 저장 실패 때만 (`js/views/blocks.js` `release()`)
원래 코드: 서버 저장이 **성공해도** 화면 메모리(`localHist`)에 이력 1줄을 넣고, 그 사용자·종목을 숨김 목록(`removed`)에 올렸습니다. 1초 새로고침 때 서버 이력에도 같은 차단이 들어와서, 표가 `localHist + 서버 이력`을 합쳐 그리면 2줄이 됐습니다.
```js
const saved = await mutate("POST", "/api/blocks/" + encodeURIComponent(b.user) + "/release", { market: b.market });
removed[b.user + "|" + b.market] = true;
const until = new Date(b.blocked_until).getTime();
localHist.unshift({ user: b.user, market: b.market, ... reason: "manual" });
active = active.filter(x => x !== b);
toast(...);
drawAll();
```
바꾼 코드: 저장에 실패했을 때만 임시로 남기고, 성공하면 바로 서버 데이터를 다시 받아 옵니다.
```js
if (!saved) {
  removed[b.user + "|" + b.market] = true;
  const until = new Date(b.blocked_until).getTime();
  localHist.unshift({ user: b.user, market: b.market, ... reason: "manual" });
}
active = active.filter(x => x !== b);
toast(...);
drawAll();
if (saved) await load();
```
- 이렇게 한 이유: 임시 기록은 서버에 저장할 수 없는 예시 데이터 모드를 위한 것이라, 서버가 저장한 경우에는 필요 없습니다.

### 2. 서버 데이터를 받으면 임시 기록 비우기 (`js/views/blocks.js` `load()`)
원래 코드: `removed`가 탭을 새로고침할 때까지 남아 있었습니다. 해제해도 그날 누적 거래대금은 그대로라 같은 사용자가 같은 종목에서 다시 거래하면 바로 재차단되는데(CLAUDE.md 미결정 항목 "해제 직후 재차단"), 그 새 차단이 진행 중 목록에서 숨겨졌습니다.
```js
ctx.setStatus(mock);
active = a.data.filter(x => !removed[x.user + "|" + x.market]);
```
바꾼 코드:
```js
ctx.setStatus(mock);
if (!mock) {
  localHist.length = 0;
  for (const k in removed) delete removed[k];
}
active = a.data.filter(x => !removed[x.user + "|" + x.market]);
```

## 구현
백엔드 담당 요청으로 Claude(Opus)가 직접 수정했습니다. `blocks.js` 한 파일, 줄바꿈(CRLF) 유지.

## 검증
| 확인한 것 | 방법 | 결과 |
|---|---|---|
| 해제 직후 이력 줄 수 | 클라우드 테스트 DB에 DOGE 더미 가격 -21.5%를 넣고 user_004를 차단 → 헤드리스 Chrome으로 `#/blocks`에서 수동 해제 → 0.2초·1.5초·3초 뒤 차단 이력 행 읽기 | 세 번 모두 1줄 (전에는 2줄, 0.5초 시점에는 빈 표) |
| 재차단 표시 | 해제 뒤 같은 user_004가 DOGE에서 3천만 원 거래 → 2.5초 뒤 진행 중 목록 읽기 | 새 차단이 보임 (전에는 안 보임) |
| 예시 데이터 표시 | `#status-badge` | 안 뜸 |

- 확인하지 못한 것: 서버를 끈 상태(예시 데이터 모드)에서 해제했을 때의 임시 표시. 코드 경로는 예전과 같습니다.

## 알아 둘 점
- 해제 직후 재차단은 백엔드 규칙상 생길 수 있습니다. 막을지는 아직 정하지 않았습니다.

## 아직 정하지 않은 것
- 해제 직후 재차단 처리 (CLAUDE.md "아직 정하지 않은 것")
