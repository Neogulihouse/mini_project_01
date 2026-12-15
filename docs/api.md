# 백엔드(detector) API 명세

**대시보드(`dashboard/`)가 기준이다.** 주소·필드 이름·값 형식은 `dashboard/js/api.js`, `views/*.js`, `mock.js`, `mock-extra.js`가 기대하는 모양 그대로다. 예시 응답은 레포 `API/` 폴더 CSV(12/5 실제 데이터)와 더미 거래로 실제 서버에서 받은 값이다.

## 기본
| 항목 | 값 |
|---|---|
| 대시보드 화면 (로컬) | `http://localhost:8000/` (detector가 `dashboard/` 폴더를 같이 서빙) |
| API 주소 (로컬) | `http://localhost:8000/api/...` (화면과 같은 주소라 상대 경로 `/api/...` 그대로 동작) |
| API 문서 화면 | `http://localhost:8000/docs` |
| 형식 / 인증 | JSON, UTF-8 / 없음 |

### ⚠ 주의사항
- **로컬에서는 `http://localhost:8000/`으로 화면을 연다.** `dashboard/index.html`을 파일로 직접 열거나 다른 포트로 띄우면 `/api`가 백엔드로 안 가고, 화면은 조용히 예시(mock) 데이터를 보여 준다. 상단에 예시 데이터 표시(`#status-badge`)가 뜨면 연결이 안 된 것이다.
- **새 알림·팝업은 몇 초마다 다시 불러서(polling) 확인한다.** 서버가 먼저 알려 주는 기능(웹소켓)은 없다.
- **로그인이 없다.** 상태 변경·메모·사건 처리를 한 사람은 요청에 `assignee`가 없으면 `진성현`(화면 코드의 `ME`, 환경변수 `DEFAULT_ASSIGNEE`)으로 기록된다.
- **차단 규칙**: 더미 가격이 위험 단계(±20%)인 종목에서만 당일 누적 1% 이상이면 10분 차단. 종목 단계 = 더미 가격(`dummy_prices`)의 전일 종가 대비 변동률로 서버가 계산. 위험 단계가 아니거나 더미 가격이 없으면(10초 넘게 갱신 안 됨) 1%를 넘어도 통과. 아래 "더미 가격 저장소" 참고.
- **실제 시세와 더미 가격은 따로다.** 대시보드 시세 카드·종목 시세 = 실제 빗썸(`latest_prices` 1초, `tickers` 1분). 급등락 알림(주의·경고·위험) = 더미 1분 이력(`dummy_tickers`), 차단 판정 = 더미(`dummy_prices`). 더미 가격은 시세 카드에 안 나온다. 알림 상세의 `prev_close`·`price`는 더미 급등락 알림이면 그 1분의 더미 가격이다.
- **아직 안 정한 것**: 차단 알림 단계(임시 `danger`).

### 값 형식
| 항목 | 형식 | 예 |
|---|---|---|
| 시각 | KST, 시간대 포함 ISO | `"2026-12-05T21:07:00+09:00"` |
| 알림 번호 / 사건 번호 | 문자열 | `"ALT-0042"` / `"CASE-012"` |
| 알림 유형 `type` | `price_up` / `price_down` / `volume` / `block` | |
| 단계 `stage` | `normal`(시세만) / `info` / `caution` / `warning` / `danger` | |
| 알림 상태 `status` | `open` / `checking` / `done` / `false_positive` | 미처리 / 확인 중 / 조치 완료 / 오탐 종결 |
| 사건 상태 | `investigating` / `closed` | 조사 중 / 종결 |
| 알림 값 `value` | 문자열 | 급등락·거래량 `"+21.40%"`, 차단 `"1.42%"` |
| `signed_change_rate` | 비율 | `-0.155392` = -15.54% |
| `ratio_pct`, 오탐률, SLA | 이미 % | `1.06` = 1.06% |
| 금액 | 원 단위 숫자 | `1668405749.16` |

모든 응답 헤더에 `X-Pod-Name`(응답한 서버 이름)이 붙는다.

---

## 목록
| 메서드 | 주소 | 화면 |
|---|---|---|
| GET | [/api/summary](#get-apisummary) | 대시보드 상단 카드 4개 |
| GET | [/api/markets](#get-apimarkets) | 대시보드·종목 시세 카드 |
| GET | [/api/alerts](#get-apialerts) | 대시보드 최근 알림(`limit=10`), 알림·사건 화면(`limit=100`) |
| PATCH | [/api/alerts/{alert_id}](#patch-apialertsalert_id) | 알림 상세: 상태 변경·메모 저장 |
| GET | [/api/alerts/daily](#get-apialertsdaily) | 대시보드 일별 적출 알림 |
| GET | [/api/alerts/stages](#get-apialertsstages) | 대시보드 단계별 알림 분포 도넛 |
| GET | [/api/blocks/active](#get-apiblocksactive) | 대시보드·차단 관리: 진행 중 차단 |
| GET | [/api/blocks/history](#get-apiblockshistory) | 차단 관리: 차단 이력 |
| POST | [/api/blocks/{user}/release](#post-apiblocksuserrelease) | 차단 관리: 수동 해제 |
| GET | [/api/cases](#get-apicases), [/api/cases/{case_id}](#get-apicases) | 사건 목록·상세 |
| PATCH | [/api/cases/{case_id}](#patch-apicasescase_id) | 사건 메모 저장·종결·재개 |
| GET | [/api/markets/{market}/history](#get-apimarketsmarkethistory) | 종목 시세: 7일 가격·거래량·일자별 표 |
| GET | [/api/stats](#get-apistats) | 통계 화면 |
| GET | [/api/infra/status](#get-apiinfrastatus) | 인프라 상태 화면 |
| POST/GET | [/api/trades](#post-apitrades) | 거래 접수(더미 생성기·시연) / 거래 기록 |
| GET | [/api/dummy/prices](#더미-가격-저장소-차단-판정용-더미-생성기-담당자용) | 지금 더미 가격 (확인용, 화면에서는 안 씀) |
| GET | /api/markets/{market}/tickers, /health, /health/db | 1분 시세 원본 / 서버 상태 |

---

## GET /api/summary
이번 주 = 오늘 포함 최근 7일, 지난주 = 그 전 7일.

| 필드 | 의미 |
|---|---|
| `week_alerts`, `week_alerts_delta_pct` | 이번 주 알림 수, 지난주 대비 증감률(%, 정수. 지난주 0이면 100 또는 0) |
| `blocked_users`, `blocked_users_delta` | 이번 주 차단된 사용자 수(인원), 지난주 대비 차이(명) |
| `false_positive_rate`, `false_positive_delta_pp` | 오탐률 = 오탐 종결 ÷ (조치 완료 + 오탐 종결), 지난주 대비 %p. 종결된 알림이 없으면 0 |
| `sla_rate`, `sla_target` | SLA 준수율 = 기한(발생 + 30분) 안에 종결 ÷ (종결됐거나 기한이 지난 알림). 대상이 없으면 100. 목표 95 |
| `alerts_today`, `blocked_users_now`, `as_of` | 참고값 (화면에서 아직 안 씀) |

```json
{"week_alerts": 9, "week_alerts_delta_pct": 100, "blocked_users": 2, "blocked_users_delta": 2,
 "false_positive_rate": 50.0, "false_positive_delta_pp": 50.0, "sla_rate": 0.0, "sla_target": 95.0,
 "alerts_today": 2, "blocked_users_now": 1, "as_of": "2026-12-11T11:13:34+09:00"}
```
> 12/5 CSV 알림은 처리 기한(30분)이 지났는데 아직 미처리라 SLA가 0%로 나온다. 정상 계산이다.

## GET /api/markets
종목 3개(BTC, ETH, DOGE 순). 시세가 아직 없으면 `trade_price` 0(화면: 가격 미수집), `stage` `normal`.
- **현재가 = DB `latest_prices`** (`source` `"LIVE"`). collector `loop`가 1초마다 빗썸 현재가로 덮어쓴다. 단계는 그 변화율로 계산. 여러 detector Pod가 같은 값을 보도록 파일이 아니라 DB에 둔다.
- 없거나 10초보다 오래됐으면(수집기 꺼짐, 재생·서버만 실행) DB의 마지막 1분 시세 (`source` `"API"` 또는 `"CSV"`).
- 대시보드 첫 화면은 시세 카드만 **1초마다** 이 API를 다시 부른다. 종목 이름·7일 평균은 1분 동안 재사용해서 가볍다.
```json
[{"market": "KRW-BTC", "name": "비트코인", "symbol": "B",
  "trade_price": 59229000.0, "prev_closing_price": 70126000.0, "signed_change_rate": -0.155392, "stage": "warning",
  "collected_at": "2026-12-05T23:59:00+09:00", "source": "CSV",
  "avg_trade_price_7d": 166840574916.14, "block_threshold": 1668405749.16}]
```
`avg_trade_price_7d`(7일 평균 일 거래대금), `block_threshold`(차단 기준 = 그 1%)는 더미 거래 생성기가 쓴다.

## GET /api/alerts
알림 **배열**, 최신순.

| 파라미터 | 기본값 | 설명 |
|---|---|---|
| `limit` / `offset` | 100 / 0 | 최대 1000 |
| `market`, `type`, `stage`, `status` | (전체) | 선택 필터 (화면은 안 쓰고 받은 뒤 직접 거른다) |

```json
[{
  "alert_id": "ALT-0002", "market": "KRW-BTC", "type": "price_down", "stage": "warning",
  "value": "-15.48%", "measured_value": -15.48, "status": "done",
  "created_at": "2026-12-05T21:07:00+09:00",
  "detail": {"prev_close": 70126000.0, "price": 59270000.0, "rule": "전일 종가 대비 -15.48% → ±15% 초과 → 경고"},
  "assignee": "진성현", "user": null, "memo": "급락 확인, 시장 전반 하락",
  "history": [
    {"at": "2026-12-05T21:07:00+09:00", "action": "알림 발생 (자동 감지)", "by": "detector"},
    {"at": "2026-12-11T11:13:34+09:00", "action": "확인 시작", "by": "진성현"},
    {"at": "2026-12-11T11:13:34+09:00", "action": "조치 완료", "by": "진성현"},
    {"at": "2026-12-11T11:13:34+09:00", "action": "메모 추가", "by": "진성현"}
  ]
}]
```
- `detail.price`, `detail.prev_close`: 알림 시각 직전 1분 시세
- `user`: 차단 알림일 때 차단된 사용자, 나머지는 `null`. 차단 알림 `rule`은 `"user_001: 더미 가격이 위험 단계(±20%)인 종목에서 당일 누적 거래대금이 ..."`
- `assignee`: 아직 아무도 처리하지 않았으면 `null` (화면: 미지정)
- 차단 알림(`block`)은 차단과 동시에 서버가 `status: "done"`, `assignee: "시스템"`, 처리 이력 `자동 차단 (조치 완료)`로 닫는다 (차단 자체가 조치). 예전 버전이 미처리로 남긴 차단 알림은 detector 시작 때 같은 방식으로 닫는다.

## PATCH /api/alerts/{alert_id}
알림 상세의 상태 변경·메모 저장. `alert_id`는 `ALT-0042`. 바뀐 알림 전체를 돌려준다(`GET /api/alerts` 한 건과 같은 모양).

```json
{"status": "done", "memo": "처리 내용", "assignee": "진성현"}
```
| 필드 | 설명 |
|---|---|
| `status` | `open` / `checking` / `done` / `false_positive`. 바뀌면 이력에 `확인 시작` / `조치 완료` / `오탐 종결` / `미처리로 변경` |
| `memo` | 바뀌고 비어 있지 않으면 이력에 `메모 추가` |
| `assignee` | 선택. 비우면 `진성현`. 처음 처리할 때 담당자로 지정된다 |

- `done`·`false_positive`가 되면 종결 시각이 기록되어 오탐률·평균 처리 시간·SLA에 들어간다.
- 없는 알림 404, 잘못된 상태 값 422.

## GET /api/alerts/daily
`days`(기본 7, 오늘 포함). 날짜 오름차순, 알림 없는 날은 0.
```json
[{"date": "2026-12-05", "count": 7}, {"date": "2026-12-06", "count": 0}, "...", {"date": "2026-12-11", "count": 2}]
```

## GET /api/alerts/stages
최근 `days`(기본 7)일. `volume`은 거래량 급증, 나머지(급등락·차단)는 알림 단계대로 센다 (`/api/stats`의 `daily`와 같은 기준). 차단 알림은 현재 `danger`(BLOCK_ALERT_LEVEL)로 들어간다.
```json
{"caution": 3, "warning": 3, "danger": 1, "volume": 0}
```

## GET /api/blocks/active
진행 중인 차단, 해제 시각 빠른 순.
```json
[{"block_id": 2, "user": "user_002", "user_id": 2, "market": "KRW-DOGE", "ratio_pct": 1.06,
  "blocked_at": "2026-12-11T11:13:22+09:00", "blocked_until": "2026-12-11T11:23:22+09:00",
  "message": "user_002의 거래가 차단되었습니다."}]
```
- `user`는 가리지 않은 이름(`user_002`). 수동 해제 주소에 그대로 쓴다.
- `ratio_pct` = 당일 누적 ÷ 7일 평균 일 거래대금(%)

## GET /api/blocks/history
끝난 차단, 최신순. `limit`(기본 20).
```json
[{"block_id": 1, "user": "user_001", "user_id": 1, "market": "KRW-DOGE", "ratio_pct": 1.06,
  "blocked_at": "2026-12-11T11:13:22+09:00", "released_at": "2026-12-11T11:13:34+09:00", "reason": "manual"}]
```
`reason`: 10분을 채우고 끝났으면 `auto`(자동 만료), 그 전에 끝났으면 `manual`(수동 해제).

## POST /api/blocks/{user}/release
차단 수동 해제. `{user}`는 `user_001` 또는 user_id.
```json
요청 {"market": "KRW-DOGE"}          (비우면 그 사용자의 모든 진행 중 차단)
응답 {"user": "user_001", "released": 1, "markets": ["KRW-DOGE"], "released_at": "2026-12-11T11:13:34+09:00"}
```
진행 중인 차단이 없으면 404. 해제하면 그 차단 알림의 처리 이력에 `차단 수동 해제`가 남는다.

## GET /api/cases
사건 = **같은 종목·같은 날 알림 2건 이상**. 목록을 부를 때 새 묶음이 있으면 자동으로 사건을 만든다. 최신순.
`GET /api/cases/{case_id}`는 한 건(같은 모양).
```json
[{
  "case_id": "CASE-001", "market": "KRW-BTC", "top_stage": "warning",
  "alert_ids": ["ALT-0001", "ALT-0002"], "status": "closed", "assignee": "진성현",
  "created_at": "2026-12-05T07:47:00+09:00",
  "summary": "비트코인 12/05 알림 2건 (최고 경고): 시세 급락 2건",
  "memo": "조사 메모",
  "timeline": [
    {"at": "2026-12-05T07:47:00+09:00", "text": "시세 급변(하락) · -8.74%", "kind": "price_down", "alert_id": "ALT-0001"},
    {"at": "2026-12-05T21:07:00+09:00", "text": "시세 급변(하락) · -15.48%", "kind": "price_down", "alert_id": "ALT-0002"}
  ]
}]
```
- `summary`: 직접 적은 게 없으면 알림으로 자동 작성
- `assignee`: 아무도 안 맡았으면 `"미지정"`

## PATCH /api/cases/{case_id}
```json
{"status": "closed", "memo": "조사 메모", "summary": "직접 쓴 요약", "assignee": "진성현"}
```
모두 선택. `status`는 `investigating` / `closed`. 담당자가 없으면 `assignee`(기본 `진성현`)로 지정된다. 바뀐 사건 전체를 돌려준다.

## GET /api/markets/{market}/history
오늘 포함 최근 `days`(기본 7)일, 날짜 오름차순.
```json
[{"date": "2026-12-05", "open": 70126000.0, "close": 59229000.0, "high": 70366000.0, "low": 57201000.0,
  "volume": 5555.09, "trade_value": 344444041459.04},
 {"date": "2026-12-08", "open": 0, "close": 0, "high": 0, "low": 0, "volume": 0, "trade_value": 0}]
```
| 필드 | 출처 |
|---|---|
| `open` | 그날 일 캔들의 전일 종가 |
| `close` | 다음 날 일 캔들의 전일 종가 → 없으면 그날 마지막 1분 시세 → 없으면 0 (화면: 미수집) |
| `high`, `low` | 그날 1분 시세 최고·최저 (없으면 0) |
| `volume`, `trade_value` | 일 캔들 누적 거래량·거래대금 (오늘처럼 캔들이 없으면 0) |

> CSV만 넣은 상태에서는 12/8 이후가 0이다. `collector`의 `daily`(실제 빗썸)를 돌리면 채워진다.

## GET /api/stats
`days` = 7 또는 30 (화면 선택). KPI는 바로 이전 같은 길이 기간과 비교.
```json
{
  "kpi": {"total_alerts": 9, "total_delta_pct": 100, "fp_rate": 50.0, "fp_delta_pp": 50.0,
          "avg_handle_min": 8446.6, "avg_handle_delta_min": 8446.6, "sla_rate": 0.0, "sla_target": 95.0},
  "daily": [{"date": "2026-12-05", "caution": 3, "warning": 3, "danger": 1, "volume": 0}, "..."],
  "by_type": {"price_up": 0, "price_down": 7, "volume": 0, "block": 2},
  "by_market": {"KRW-BTC": 3, "KRW-ETH": 2, "KRW-DOGE": 4},
  "fp_trend": [{"date": "2026-12-05", "rate": 50.0}, "..."]
}
```
- `daily`: 거래량 급증은 `volume`, 나머지(급등락·차단)는 단계별로 센다. 그래서 일별 합계 = `total_alerts`
- `avg_handle_min`: 종결된 알림의 (종결 − 발생) 평균(분). 예시는 12/5 알림을 12/11에 처리해서 크게 나온 것
- `fp_trend`: 그날 발생한 알림 중 종결된 것의 오탐률

## GET /api/infra/status
- 실제 측정: DB 응답 시간·버전, 수집기 상태(마지막 `API` 시세가 2분 이내면 정상, 10분 이내면 지연, 그 외 장애), 24시간 수집 성공률(1분 수집 횟수 ÷ 1440)
- **HPA·파드 (쿠버네티스 안)**: detector가 ServiceAccount `was`(CD 레포 `k8s/base/was-rbac.yaml`, 읽기 전용)로 쿠버네티스 API를 직접 읽는다 (`detector/k8s_status.py`, Pod마다 2초 캐시).
  - `hpa`: HPA `HPA_NAME`(기본 `was`)의 `current`(지금 replica), `desired`(늘리거나 줄이려는 replica), `min`, `max`, `cpu_pct`(HPA가 본 평균 CPU %), `target_pct`
  - `pods[]`: 네임스페이스의 모든 파드 이름·노드·상태·재시작 횟수. CPU(`cpu_m`)·메모리(`mem_mi`)는 metrics API가 없으면 0
  - `k8s_live`: 위 값을 실제로 읽었으면 `true`. 쿠버네티스 밖(로컬)이거나 읽기 실패면 `false` → HPA는 환경변수 고정값(`HPA_CURRENT`·`HPA_MIN`·`HPA_MAX`·`HPA_TARGET`, CPU 0), 파드는 이 서버 1개
- 고정값·환경변수: dashboard 상태(`DASHBOARD_STATUS`, 기본 ok), 플랫폼(`PLATFORM_*`)
- 화면은 1초마다 부른다. 부하 때문에 응답이 3초를 넘겨도 한 번 받은 실제 값이 있으면 예시 데이터로 바꾸지 않고 마지막 값을 보여 준다.

필드는 `services[]`, `collector`, `hpa`, `pods[]`, `platform`, `k8s_live`. 모양은 `dashboard/js/mock-extra.js`의 `buildInfra()`와 같다.

## POST /api/trades
거래 1건 접수 → 차단 판정 (더미 거래 생성기·시연용). **더미 가격이 위험 단계인 종목에서만** 차단한다. 요청에 가격은 안 보낸다 (서버가 `dummy_prices`를 읽는다).
```json
요청 {"user_id": 1, "market": "KRW-DOGE", "ask_bid": "BID", "trade_amount": 30000000}
```
| 결과 | 주요 필드 |
|---|---|
| 통과 | `"status": "ACCEPTED"`, `"ratio_pct": 0.6598`, `"market_level": "DANGER"`, `"dummy_price": 785`, `"dummy_change_pct": -21.5` |
| 통과 (위험 단계 아님) | `"status": "ACCEPTED"`, `"ratio_pct": 1.1987`, `"market_level": "WARNING"` (1%를 넘어도 통과) |
| 통과 (더미 가격 없음) | `"status": "ACCEPTED"`, `"market_level": null`, `"dummy_price": null` |
| 차단 시작 (이 거래는 거절) | `"status": "REJECTED"`, `"blocked": true`, `"message": "user_001의 거래가 차단되었습니다."`, `"reject_reason": "대량 거래 차단 (더미 가격 위험 단계 -21.50%, 당일 누적 80,000,000원 ≥ 기준 75,775,342원)"`, `"block": {"block_id", "alert_id", "market", "ended_at"}` |
| 이미 차단 중 | `"status": "REJECTED"`, `"reject_reason": "차단 중 (11:23:22까지)"` |

`GET /api/trades?limit=50&user_id=&status=ACCEPTED|REJECTED`: 거래 기록, 최신순. 판정에 쓴 `dummy_price`, `dummy_change_rate`(비율), `dummy_level`도 같이 나온다.

## 더미 가격 API (차단 판정용, PC의 더미 생성기가 사용)
PC의 `dummy/live_dummy.py`는 DB에 직접 붙지 않고 이 API로 보낸다 (RDS는 private). 실제 시세(`latest_prices`, `tickers`)는 건드리지 않는다.
쓰기(POST)는 헤더 `X-Dummy-Token`이 서버 환경변수 `DUMMY_TOKEN`과 같아야 한다 (쿠버네티스: Secret `dummy-token`). `DUMMY_TOKEN`이 비어 있으면(로컬) 검사하지 않는다.

| 메서드 | 주소 | 내용 |
|---|---|---|
| GET | `/api/dummy/state` | 종목별 실제 전일 종가(`latest_prices` → `tickers` → 일 캔들 순) + 지금 더미 가격. 생성기가 시작할 때 기준값으로 씀 |
| POST | `/api/dummy/prices` | 더미 가격 저장. 시각과 단계는 서버가 정함. `minute: true`면 1분 이력(`dummy_tickers`)도 저장하고 급등락 알림을 판정 (응답 `alerts_created`) |
| POST | `/api/dummy/reset` | 이전 더미 데이터 삭제 (더미 가격, 거래, 차단, 차단 알림·더미 급등락 알림과 처리 이력) |
| GET | `/api/dummy/prices` | 지금 더미 가격과 단계 확인 (토큰 없이, 화면에서는 안 씀) |

```json
POST /api/dummy/prices   (X-Dummy-Token: ...)
{"prices": [{"market": "KRW-DOGE", "dummy_price": 80.22, "prev_closing_price": 65.16}], "minute": false}
→ {"saved": 1, "minute": false, "at": "2026-12-14T10:54:17+09:00", "levels": {"KRW-DOGE": "DANGER"}}
```
- 더미 가격 = 실제 전일 종가 × (1 ± 0.08~0.25). 생성기는 주의(9~14%)·경고(16~19%)·위험(21~24.5%) 구간을 번갈아 오간다.
- 급등락 알림: `minute: true`로 저장할 때 서버가 판정한다. 같은 종목의 직전 1분 이력(2분 이내)이 같은 단계·같은 방향이면 알림, 같은 날·종목·유형·단계는 1번만. 알림 `detected_at` = 그 1분 이력 시각.
- 차단 판정 때 서버는 `dummy_price ÷ prev_closing_price − 1`로 단계를 계산한다 (±8 주의, ±15 경고, ±20 위험).
- `dummy_prices.updated_at`이 거래 시각과 10초 넘게 차이 나면(`DUMMY_MAX_AGE_SEC`) `dummy_tickers`에서 거래 직전 2분 안의 값을 쓴다. 둘 다 없으면 위험 단계가 아닌 것으로 보고 통과시킨다.
- 응답 예시 (`GET /api/dummy/prices`):
```json
[{"market": "KRW-DOGE", "dummy_price": 80.22, "prev_closing_price": 65.16, "change_pct": 23.11,
  "level": "DANGER", "updated_at": "2026-12-14T10:54:17+09:00", "age_sec": 0, "fresh": true}]
```

## 에러
| 코드 | 언제 | 응답 예 |
|---|---|---|
| 404 | 없는 알림·사건·사용자·종목, 진행 중 차단 없음 | `{"detail": "ALT-9999 없음"}` |
| 422 | 값 형식 오류 | `{"detail": [{"loc": ["body","status"], "msg": "Input should be 'open', 'checking', 'done' or 'false_positive'", ...}]}` |
| 500 | DB 꺼짐 등 | `Internal Server Error` (화면은 예시 데이터로 바뀜) |
