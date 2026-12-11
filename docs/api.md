# 백엔드(detector) API 명세

대시보드 연동용. 예시 응답은 레포 `API/` 폴더 CSV(12/5 실제 데이터)와 더미 거래로 실제 서버에서 받은 값이다.

## 기본
| 항목 | 값 |
|---|---|
| 주소 (로컬) | `http://localhost:8000` |
| 문서 화면 | `http://localhost:8000/docs` (모든 API를 눌러서 호출 가능) |
| 형식 | JSON, UTF-8 |
| CORS | 모든 출처 허용 (`file://`로 연 html이나 다른 포트의 화면에서도 호출 가능) |
| 인증 | 없음 |

### ⚠ 주의사항
- **아직 안 정한 것** (바뀔 수 있음)
  - 차단 알림 단계: 지금은 임시로 `DANGER`(위험)로 들어간다.
  - 차단 사용자 카드: 인원(`blocked_users_today`)으로 할지 건수(`blocks_today`)로 할지 미정. API는 둘 다 내려 준다.
  - 상단 빈 카드 2개: 무엇을 보여줄지 미정.
- **새 알림·팝업은 몇 초마다 다시 불러서(polling) 확인하는 방식이다.** 서버가 먼저 알려 주는 기능(웹소켓)은 없다. 방법은 [GET /api/alerts](#get-apialerts) 아래 "새 알림 팝업" 참고.

### 공통 규칙
- **시각**: KST 기준, 시간대 표시 없는 ISO 문자열 `"2026-12-05T21:07:00"`. 변환 없이 한국 시각으로 표시하면 된다.
- **금액**: 원 단위 숫자 (`1668405749.16`). 표시할 때 반올림·천 단위 콤마는 화면에서 처리.
- **`signed_change_rate`**: 비율 (`-0.155392` = -15.54%). 화면에서 ×100.
- **`measured_value`, `ratio_pct`**: 이미 % 단위 (`-15.48` = -15.48%, `1.0189` = 1.02%).
- **응답 헤더 `X-Pod-Name`**: 응답한 서버(Pod) 이름. 인프라 단계에서 Pod가 늘어나는 걸 보여 줄 때 사용.

### 코드값과 화면 표시
| 필드 | 값 | 화면 표시 |
|---|---|---|
| `alert_type` | `PRICE_UP` / `PRICE_DOWN` / `VOLUME` / `BLOCK` | 시세 급등 / 시세 급락 / 거래량 급증 / 대량 거래 차단 |
| `level` (알림) | `INFO` / `CAUTION` / `WARNING` / `DANGER` | 정보 / 주의 / 경고 / 위험 |
| `level` (시세) | `NORMAL` / `CAUTION` / `WARNING` / `DANGER` | 정상 / 주의(±8%) / 경고(±15%) / 위험(±20%) |
| `status` (알림) | `OPEN` (현재 항상 이 값) | 미처리 |
| `status` (거래) | `ACCEPTED` / `REJECTED` | 통과 / 거절 |
| `ask_bid` | `ASK` / `BID` | 매도 / 매수 |
| `source` (시세) | `API` / `CSV` | 빗썸 실시간 / 과거 데이터 재생 |

> 차단 알림(`BLOCK`)의 `level`은 임시로 `DANGER`. 확정되면 바뀔 수 있다.

---

## 목록
| 메서드 | 주소 | 화면에서 쓰는 곳 |
|---|---|---|
| GET | [/api/dashboard/summary](#get-apidashboardsummary) | 상단 숫자 카드 |
| GET | [/api/alerts](#get-apialerts) | 최근 알림 표 (알림·사건 통합) |
| GET | [/api/stats/levels](#get-apistatslevels) | 단계별 도넛 차트 |
| GET | [/api/stats/daily](#get-apistatsdaily) | 최근 7일 일별 차트 |
| GET | [/api/markets](#get-apimarkets) | 종목 시세 카드, 차단 기준 금액 |
| GET | [/api/markets/{market}/tickers](#get-apimarketsmarkettickers) | 종목 시세 그래프 |
| GET | [/api/blocks](#get-apiblocks) | 차단 관리 / 차단 팝업 |
| GET | [/api/trades](#get-apitrades) | 거래 기록 |
| POST | [/api/trades](#post-apitrades) | 거래 접수 (더미 생성기·시연용) |
| GET | [/health](#get-health-get-healthdb), [/health/db](#get-health-get-healthdb) | 서버 상태 |

---

## GET /api/dashboard/summary
상단 카드용 숫자. 파라미터 없음.

| 필드 | 의미 |
|---|---|
| `as_of` | 계산 시각 |
| `alerts_today` | 오늘(KST 0시~) 알림 수 |
| `alerts_today_by_type` | 오늘 알림 수, 유형별 |
| `alerts_this_week` | 최근 7일(오늘 포함) 알림 수 |
| `alerts_prev_week` | 그 전 7일 알림 수 (전주 대비 비교용) |
| `open_alerts` | 미처리 알림 수 (현재 전체 알림 수와 같음) |
| `blocked_users_today` | 오늘 차단된 사용자 수 (인원) |
| `blocks_today` | 오늘 차단 건수 |
| `blocked_users_now` | 지금 차단 중인 사용자 수 |

```json
{
  "as_of": "2026-12-11T10:27:48",
  "alerts_today": 3,
  "alerts_today_by_type": {"PRICE_UP": 0, "PRICE_DOWN": 0, "VOLUME": 0, "BLOCK": 3},
  "alerts_this_week": 10,
  "alerts_prev_week": 0,
  "open_alerts": 10,
  "blocked_users_today": 3,
  "blocks_today": 3,
  "blocked_users_now": 0
}
```

## GET /api/alerts
알림 목록, 최신순. 급등락·거래량·차단 알림이 모두 여기 나온다.

| 파라미터 | 기본값 | 설명 |
|---|---|---|
| `limit` | 20 | 최대 200 |
| `offset` | 0 | 페이지 넘김 |
| `alert_type` | (전체) | `PRICE_UP` / `PRICE_DOWN` / `VOLUME` / `BLOCK` |
| `level` | (전체) | `INFO` / `CAUTION` / `WARNING` / `DANGER` |
| `market` | (전체) | `KRW-BTC` 등 |
| `days` | (전체 기간) | 최근 N일 (1~90, 오늘 포함) |

- `total`: 조건에 맞는 전체 개수 (페이지 계산용)
- `alert_code`: 화면 표시용 번호 `ALT-0042`
- `user_id`, `user_name`: 차단 알림일 때만 값이 있고, 나머지는 `null`

예: `GET /api/alerts?limit=2`
```json
{
  "total": 10,
  "items": [
    {
      "alert_id": 10, "alert_code": "ALT-0010",
      "market": "KRW-DOGE", "korean_name": "도지코인", "symbol": "D",
      "user_id": 2, "user_name": "user_002",
      "alert_type": "BLOCK", "level": "DANGER", "measured_value": 1.2326,
      "status": "OPEN", "detected_at": "2026-12-11T10:10:52"
    },
    {
      "alert_id": 2, "alert_code": "ALT-0002",
      "market": "KRW-BTC", "korean_name": "비트코인", "symbol": "B",
      "user_id": null, "user_name": null,
      "alert_type": "PRICE_DOWN", "level": "WARNING", "measured_value": -15.48,
      "status": "OPEN", "detected_at": "2026-12-05T21:07:00"
    }
  ]
}
```
`measured_value` 의미: 급등락 = 전일 종가 대비 변화율(%), 거래량 = 7일 평균 대비 증가율(%), 차단 = 당일 누적 ÷ 7일 평균 일 거래대금(%).

**새 알림 팝업**: 마지막으로 본 `alert_id`를 저장해 두고, 몇 초마다 `GET /api/alerts?limit=5`를 불러 그보다 큰 `alert_id`가 있으면 팝업을 띄운다.

## GET /api/stats/levels
최근 N일 알림 개수를 단계별로 센다. 도넛에 차단 알림을 넣을지는 화면에서 `by_type_level`로 골라서 그리면 된다.

| 파라미터 | 기본값 | 설명 |
|---|---|---|
| `days` | 7 | 1~90, 오늘 포함 |

```json
{
  "since": "2026-12-05T00:00:00",
  "by_level": {"INFO": 0, "CAUTION": 3, "WARNING": 3, "DANGER": 4},
  "by_type_level": [
    {"alert_type": "PRICE_DOWN", "level": "CAUTION", "count": 3},
    {"alert_type": "PRICE_DOWN", "level": "WARNING", "count": 3},
    {"alert_type": "PRICE_DOWN", "level": "DANGER", "count": 1},
    {"alert_type": "BLOCK", "level": "DANGER", "count": 3}
  ]
}
```

## GET /api/stats/daily
최근 N일 날짜별·유형별 알림 수. 날짜 오름차순, 알림 없는 날도 0으로 들어 있다.

| 파라미터 | 기본값 | 설명 |
|---|---|---|
| `days` | 7 | 1~90, 오늘 포함 |

예: `GET /api/stats/daily?days=2`
```json
[
  {"date": "2026-12-10", "PRICE_UP": 0, "PRICE_DOWN": 0, "VOLUME": 0, "BLOCK": 0, "total": 0},
  {"date": "2026-12-11", "PRICE_UP": 0, "PRICE_DOWN": 0, "VOLUME": 0, "BLOCK": 3, "total": 3}
]
```

## GET /api/markets
종목별 최신 1분 시세 + 차단 기준. 파라미터 없음. 종목 3개(BTC, DOGE, ETH) 배열.

| 필드 | 의미 |
|---|---|
| `trade_price` | 최신 현재가 (원) |
| `prev_closing_price` | 전일 종가 |
| `signed_change_rate` | 전일 종가 대비 변화율 (비율, ×100 하면 %) |
| `level` | 시세 단계 |
| `collected_at` | 시세 수집 시각 |
| `avg_trade_price_7d` | 7일 평균 일 거래대금 (원) |
| `block_threshold` | 차단 기준 금액 = 7일 평균 × 1% |

시세나 일 캔들이 아직 없으면 해당 필드가 `null`이다.

```json
[
  {
    "market": "KRW-BTC", "korean_name": "비트코인", "symbol": "B",
    "trade_price": 59229000.0, "prev_closing_price": 70126000.0,
    "signed_change_rate": -0.155392, "level": "WARNING",
    "collected_at": "2026-12-05T23:59:00", "source": "CSV",
    "avg_trade_price_7d": 166840574916.1412, "avg_days": 7,
    "block_threshold": 1668405749.161412
  }
]
```

## GET /api/markets/{market}/tickers
한 종목의 최근 N분 1분 시세, 시간 오름차순. 기준은 그 종목의 **가장 최근 수집 시각**이다.

| 파라미터 | 기본값 | 설명 |
|---|---|---|
| `market` (주소) | - | `KRW-BTC` / `KRW-ETH` / `KRW-DOGE` |
| `minutes` | 60 | 1~1440 |

예: `GET /api/markets/KRW-BTC/tickers?minutes=3`
```json
[
  {"trade_price": 59137000.0, "signed_change_rate": -0.156704, "level": "WARNING", "collected_at": "2026-12-05T23:57:00"},
  {"trade_price": 59105000.0, "signed_change_rate": -0.15716, "level": "WARNING", "collected_at": "2026-12-05T23:58:00"}
]
```

## GET /api/blocks
차단 기록, 최신순.

| 파라미터 | 기본값 | 설명 |
|---|---|---|
| `active` | false | `true`면 지금 차단 중인 것만 |
| `limit` | 50 | 최대 500 |

```json
[
  {
    "block_id": 3, "user_id": 2, "user_name": "user_002",
    "market": "KRW-DOGE", "alert_id": 10,
    "today_amount": 93404469.0, "threshold_amount": 75775341.58,
    "started_at": "2026-12-11T10:10:52", "ended_at": "2026-12-11T10:20:52",
    "is_active": false,
    "message": "user_002의 거래가 차단되었습니다."
  }
]
```
- `today_amount`: 차단 시점 당일 누적 거래대금, `threshold_amount`: 차단 기준 금액
- `message`를 그대로 화면에 표시하면 된다.

## GET /api/trades
거래 기록, 최신순.

| 파라미터 | 기본값 | 설명 |
|---|---|---|
| `limit` | 50 | 최대 500 |
| `user_id` | (전체) | 특정 사용자만 |
| `status` | (전체) | `ACCEPTED` / `REJECTED` |

```json
[
  {
    "trade_id": 304, "user_id": 13, "user_name": "user_013",
    "market": "KRW-ETH", "ask_bid": "BID", "trade_amount": 4145164.0,
    "traded_at": "2026-12-11T10:10:57", "status": "ACCEPTED", "reject_reason": null
  }
]
```

## POST /api/trades
거래 1건 접수 → 차단 판정. 대시보드 화면에서는 보통 안 쓰고, 더미 거래 생성기(`dummy/generate_trades.py`)와 시연에서 쓴다.

요청
```json
{"user_id": 1, "market": "KRW-BTC", "ask_bid": "BID", "trade_amount": 700000000}
```
| 필드 | 필수 | 설명 |
|---|---|---|
| `user_id` | O | 더미 사용자 1~100 (`dummy/seed_users.py`로 생성) |
| `market` | O | `KRW-BTC` / `KRW-ETH` / `KRW-DOGE` |
| `ask_bid` | O | `ASK` / `BID` |
| `trade_amount` | O | 거래 금액(원), 0보다 커야 함 |
| `traded_at` | X | 거래 시각. 비우면 서버 현재 시각 |

응답: 통과
```json
{
  "trade_id": 305, "status": "ACCEPTED", "blocked": false, "message": null, "block": null,
  "user_id": 50, "user_name": "user_050", "market": "KRW-ETH", "ask_bid": "BID",
  "trade_amount": 3000000, "traded_at": "2026-12-11T10:27:48",
  "today_amount": 3000000.0, "threshold_amount": 578913640.65, "ratio_pct": 0.0052,
  "avg_days": 7, "reject_reason": null, "pod": "vm"
}
```
응답: 차단 시작 (이 거래는 거절)
```json
{
  "status": "REJECTED", "blocked": true,
  "message": "user_001의 거래가 차단되었습니다.",
  "reject_reason": "대량 거래 차단 (당일 누적 1,700,000,000원 ≥ 기준 1,668,405,749원)",
  "ratio_pct": 1.0189,
  "block": {"block_id": 1, "alert_id": 8, "market": "KRW-BTC", "ended_at": "2026-12-11T10:20:20"}
}
```
응답: 이미 차단 중 (모든 종목 거절)
```json
{"status": "REJECTED", "blocked": true, "message": "user_001의 거래가 차단되었습니다.",
 "reject_reason": "차단 중 (10:20:20까지)", "ratio_pct": null}
```
(차단 응답도 통과 응답과 같은 필드를 모두 갖는다. 위는 주요 필드만 표시)

## GET /health, GET /health/db
| 주소 | 응답 | 용도 |
|---|---|---|
| `/health` | `{"status": "ok", "pod": "..."}` | 서버가 켜져 있는지 (DB 안 봄) |
| `/health/db` | `{"status": "ok", "pod": "..."}` | DB 연결까지 되는지 |

---

## 에러
| 코드 | 언제 | 응답 예 |
|---|---|---|
| 404 | 없는 사용자·종목으로 거래 | `{"detail": "user_id 999 없음"}` |
| 422 | 파라미터 형식 오류 | `{"detail": [{"loc": ["body","ask_bid"], "msg": "Input should be 'ASK' or 'BID'", ...}]}` |
| 500 | DB 꺼짐 등 서버 오류 | `Internal Server Error` |

## 화면에서 호출 예 (JavaScript)
```js
const API = "http://localhost:8000";   // 인프라 단계에서는 "" (같은 주소의 /api로 nginx가 넘김)

async function getJSON(path) {
  const res = await fetch(API + path);
  if (!res.ok) throw new Error(`${res.status} ${path}`);
  return res.json();
}

const summary = await getJSON("/api/dashboard/summary");
const alerts  = await getJSON("/api/alerts?limit=20");
const levels  = await getJSON("/api/stats/levels?days=7");
const daily   = await getJSON("/api/stats/daily?days=7");
const markets = await getJSON("/api/markets");
```

## 아직 정하지 않은 것 (화면에 영향)
- 차단 알림의 단계 라벨과 도넛 포함 여부 (현재 `DANGER`)
- 차단 사용자 카드: 인원(`blocked_users_today`) vs 건수(`blocks_today`), API는 둘 다 준다
- 상단 빈 카드 2개, 표의 상태 컬럼, "알림 5" 배지, 검색
