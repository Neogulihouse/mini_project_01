# 우상향 가즈아!! — 코인 급등락 알림 + 이상거래 차단 (백엔드 작업 기준)

이 파일은 AI 도구(Claude 등)와 팀원이 같은 기준으로 작업하기 위한 메모다. 결정이 바뀌면 여기부터 고친다.

## 서비스 3대 기능
1. **급등락 알림**: 빗썸 실시간 시세 (전일 종가 대비)
2. **접속 대응**: Terraform/EKS/ALB/HPA (인프라 레포 담당. 백엔드는 무상태로 만들어 Pod를 늘려도 되게 한다)
3. **이상거래 차단**: 더미 사용자 거래가 기준을 넘으면 그 사용자의 거래만 10분 차단

모의 거래소는 없다. 시세는 빗썸 Public API(실제 데이터), 사용자 거래는 더미 데이터다.

## 확정 규칙 (임의로 바꾸지 말 것)
| 기능 | 기준 | 주기 |
|---|---|---|
| 급등락 | 전일 종가(KST 0시) 대비 주의 ±8% / 경고 ±15% / 위험 ±20%. 20%도 **알림만** (차단 아님) | 1분 |
| 지속 조건 | 같은 단계·같은 방향이 **2회 연속**(직전 수집이 2분 이내)일 때만 알림 | |
| 중복 방지 | 같은 날·같은 종목·같은 유형·같은 단계 알림은 1번만 (코드에서 막는다) | |
| 거래량 급증 | 전날(1일 전) 거래량이 2~8일 전 7일 평균보다 **20% 이상** 많으면 알림 (level INFO) | 하루 1회 |
| 이상거래 차단 | 사용자 1명의 당일(KST 0시~) 종목별 누적 거래대금(통과된 거래만) ≥ 그 종목 7일 평균 일 거래대금의 **1%** → 그 사용자의 **모든 종목** 거래 10분 차단. 종목 전체 거래 정지는 **없음** | 거래마다 |
| 차단 표시 | "user_123의 거래가 차단되었습니다." + BLOCK 알림 | |

- 7일 평균 = 오늘 이전 최근 7개 daily_candles 행의 candle_acc_trade_price 평균.
- 기준을 넘게 만든 그 거래는 REJECTED로 기록하고 차단을 시작한다.
- `measured_value`는 **% 단위 숫자**로 저장한다. 급등락은 변화율(예 -15.48), 거래량은 7일 평균 대비 증가율(예 21.40), 차단은 누적 ÷ 7일 평균 거래대금(예 1.42).
- 모든 시각은 **KST**, 시간대 없는 DATETIME으로 저장 (DB 세션 time_zone '+09:00').
- 대시보드 "주간" = 최근 7일(오늘 포함). 담당자 처리 업무·오탐률·로그인·보고서는 구현하지 않는다.

## DB
- 기준 파일: `db/schema.sql`, `db/seed.sql` (DB 이름 `coin_alert`, 팀원 작성). 백엔드는 이 스키마를 그대로 쓴다.
- tickers (market, collected_at), daily_candles (market, candle_date_kst) UNIQUE → `INSERT ... ON DUPLICATE KEY UPDATE`.
- 백엔드는 staff, due_at, closed_at, memo를 쓰지 않는다. alerts.status는 기본 OPEN 그대로.
- MariaDB 클라이언트로 seed.sql을 넣을 때는 `--default-character-set=utf8mb4`를 붙여야 한글이 안 깨진다.

## 빗썸 API (https://api.bithumb.com, 인증 없음)
- `GET /v1/ticker?markets=KRW-BTC,KRW-ETH,KRW-DOGE`: trade_price, prev_closing_price(KST 0시), signed_change_rate
- `GET /v1/candles/days?market=X&count=9`: 최신순. [0] 오늘(제외), [1] 전날, [2]~[8] 7일 평균
- 종목: KRW-BTC, KRW-ETH, KRW-DOGE (환경변수 MARKETS로 변경 가능)

## 폴더
- `backend/collector/`: 시세 수집 + 급등락·거래량 알림. 쿠버네티스 CronJob으로 돌린다 (`tick` 1분마다, `daily` 매일 00:05).
- `backend/detector/`: FastAPI. 거래 접수(차단 판정) + 대시보드 조회 API. Deployment + HPA 대상.
- `backend/dummy/`: 더미 사용자(seed_users.py), 더미 거래 생성기(generate_trades.py, API만 사용), Locust 부하 테스트(locustfile.py)
- `db/`: 스키마 (팀원 담당)
- `API/`: 팀이 받아 둔 실제 과거 데이터 CSV. **수정 금지**

## detector API (http://localhost:8000/docs 에서 확인)
| 메서드 | 경로 | 용도 |
|---|---|---|
| POST | /api/trades | 거래 접수 → ACCEPTED/REJECTED, 차단 시 message·block 포함 |
| GET | /api/trades | 거래 기록 (user_id, status 필터) |
| GET | /api/dashboard/summary | 상단 카드: 오늘 알림(유형별), 최근 7일/그 전 7일, 미처리, 차단 인원·건수·현재 차단 중 |
| GET | /api/alerts | 알림 목록 (alert_type, level, market, days, limit, offset). alert_code = ALT-0042 |
| GET | /api/stats/levels | 최근 N일 단계별·유형×단계별 개수 (도넛) |
| GET | /api/stats/daily | 최근 N일 날짜별·유형별 개수, 빈 날 0 (막대/선 차트) |
| GET | /api/markets | 종목별 최신 시세 + 7일 평균 일 거래대금(avg_trade_price_7d)·차단 기준 금액(block_threshold) |
| GET | /api/markets/{market}/tickers | 최근 N분 시세 (차트) |
| GET | /api/blocks | 차단 기록 (active=true면 현재 차단 중만) |
| GET | /health, /health/db | probe용 |

모든 응답에는 `X-Pod-Name` 헤더(Pod 이름)가 붙는다. HPA로 Pod가 늘어날 때 응답 Pod가 바뀌는 걸 보여 주는 데 쓴다.

## 실행 (Windows cmd 기준)
```
set DB_HOST=localhost& set DB_USER=root& set DB_PASSWORD=...& set DB_NAME=coin_alert

cd backend\collector
pip install -r requirements.txt
python main.py fetch                & rem DB 없이 빗썸 호출 결과만 출력 (연결 확인용)
python main.py tick                 & rem 실제 빗썸 1회 수집 + DB 저장
python main.py daily                & rem 일 캔들 + 거래량 판정
python main.py loop                 & rem 로컬에서 계속 실행
python main.py load-daily-csv --csv "..\..\API\KRW-BTC전일종가,누적 거래대금,누적 거래량.csv" --market KRW-BTC
python main.py replay --csv "..\..\API\KRW-DOGE_분별데이터.csv" --market KRW-DOGE --date 2026-12-05 --time end-now
python main.py replay --csv "..\..\API\KRW-DOGE_분별데이터.csv" --market KRW-DOGE --date 2026-12-05 --time live --speed 1
python -m unittest discover tests

cd ..\detector
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
python -m unittest tests.test_api   & rem 테스트 DB에서만 (거래·차단 데이터를 지움)

cd ..\dummy
pip install -r requirements.txt
python seed_users.py --count 100                                     & rem user_001~user_100 (user_id 1~100)
python generate_trades.py --api http://localhost:8000 --rate 2      & rem user 1~3이 큰손 → 몇 번 거래하면 차단
locust -f locustfile.py --host http://localhost:8000                 & rem http://localhost:8089 에서 사용자 수 지정
```
- 거래 금액은 /api/markets의 실제 7일 평균 일 거래대금 기준 비율로 정한다. 일반 사용자 0.0001%~0.01%, 큰손 0.2%~0.4%, Locust 거래 0.0001%~0.001%.
- Locust는 조회 위주(요약 5 : 알림 3 : 통계 2 : 시세 2 : 거래 1)이고, 끝나면 응답 Pod별 요청 수를 출력한다.
replay `--time`: original(CSV 시각 그대로) / end-now(그날 마지막 1분 = 지금, 미래 시각 없음) / live(처리 순간의 현재 시각, 시연용).

검증 결과 (실제 12/5 데이터 replay): BTC 주의 -8.74% → 경고 -15.48%, ETH 주의 -8.10% → 경고 -15.36%,
DOGE 주의 -10.56% → 경고 -17.52% → 위험 -20.07%. 다시 돌려도 알림은 늘지 않는다.
차단: BTC 7일 평균 일 거래대금 약 1,668억 원 → 기준 약 16.7억 원.

## 아직 정하지 않은 것 (임의로 정하지 말고 담당자에게 물어볼 것)
- 차단 알림 단계 라벨(현재 임시로 DANGER, `detector/blocking.py`의 BLOCK_ALERT_LEVEL)과 도넛 포함 여부
- 거래량 "정보" 라벨 / 차단 사용자 카드(인원 vs 건수 — API는 둘 다 내려 줌) / 상단 빈 카드 2개
- 표 상태 컬럼·"알림 5" 배지 / 검색 / 전주 대비 데이터 채우는 방법
- 차단 해제 직후 재차단 (통과된 당일 누적이 그대로라 작은 거래로도 다시 걸릴 수 있음)
- 기준을 넘긴 거래 자체를 거절할지 통과시킬지 (현재 거절)
- 종목 시세·통계·차단 관리 메뉴 내용 / 인프라 메뉴 데이터 출처
