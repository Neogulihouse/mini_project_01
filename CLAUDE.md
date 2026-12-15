# 우상향 가즈아!! — 코인 급등락 알림 + 이상거래 차단 (백엔드 작업 기준)

이 파일은 AI 도구(Claude 등)와 팀원이 같은 기준으로 작업하기 위한 메모다. 결정이 바뀌면 여기부터 고친다.

## 서비스 3대 기능
1. **급등락 알림**: 더미 가격(실제 전일 종가 기준) 1분 이력으로 판정. 시세 카드·종목 시세는 빗썸 실시간 시세
2. **접속 대응**: Terraform/EKS/ALB/HPA (인프라 레포 담당. 백엔드는 무상태로 만들어 Pod를 늘려도 되게 한다)
3. **이상거래 차단**: 더미 사용자 거래가 기준을 넘으면 그 사용자의 거래만 10분 차단

모의 거래소는 없다. 시세는 빗썸 Public API(실제 데이터), 사용자 거래는 더미 데이터다.

**실제 시세와 더미 가격은 따로 저장한다 (섞지 말 것).**
- 실제 시세(최우선): collector loop → DB `latest_prices`(1초, 종목당 1줄) + `tickers`(1분) → 대시보드 시세 카드·종목 시세·거래량 알림. 실제 시세로는 급등락 알림을 만들지 않는다 (`REAL_PRICE_ALERTS=1`이면 만듦, replay 시연은 항상 만듦). 예전 `prices/latest.json` 파일은 쿠버네티스에서 Pod끼리 공유가 안 돼서 DB로 옮겼다.
- 더미 가격: **내 PC의** 더미 생성기(`dummy/live_dummy.py`)가 실제 전일 종가 × (1 ± 8~25%, 주의·경고·위험 구간을 오감)로 만들어 **서버 API로 보냄** (`POST /api/dummy/prices`, `X-Dummy-Token`) → DB `dummy_prices`(1초) + `dummy_tickers`(1분 이력) → **급등락 알림(`detector/price_alerts.py`, 1분 이력 기준)과 이상거래 차단 판정**에 사용. PC는 DB에 직접 붙지 않는다 (RDS는 private). 시세 카드·종목 시세에는 안 나온다.

## 확정 규칙 (임의로 바꾸지 말 것)
| 기능 | 기준 | 주기 |
|---|---|---|
| 급등락 | **더미 가격**의 전일 종가(KST 0시) 대비 주의 ±8% / 경고 ±15% / 위험 ±20%. 20%도 **알림만** (차단 아님) | 1분 (`dummy_tickers`) |
| 지속 조건 | 같은 단계·같은 방향이 **2회 연속**(직전 수집이 2분 이내)일 때만 알림 | |
| 중복 방지 | 같은 날·같은 종목·같은 유형·같은 단계 알림은 1번만 (코드에서 막는다) | |
| 거래량 급증 | 전날(1일 전) 거래량이 2~8일 전 7일 평균보다 **20% 이상** 많으면 알림 (level INFO) | 하루 1회 |
| 이상거래 차단 | **위험 단계(±20%) 종목에서** 사용자 1명의 당일(KST 0시~) 그 종목 누적 거래대금(통과된 거래만) ≥ 그 종목 7일 평균 일 거래대금의 **1%** → 그 사용자의 **모든 종목** 거래 10분 차단. 종목 단계 = **더미 가격**의 전일 종가 대비 변동률(서버가 `dummy_prices`에서 계산, 10초 넘게 오래되면 `dummy_tickers` 직전 2분, 그것도 없으면 위험 아님 → 통과). 위험 단계가 아니면 1%를 넘어도 통과. 종목 전체 거래 정지는 **없음** | 거래마다 |
| 차단 표시 | "user_123의 거래가 차단되었습니다." + BLOCK 알림 (차단이 곧 조치라 처음부터 조치 완료, 담당자 `시스템`) | |

- 7일 평균 = 오늘 이전 최근 7개 daily_candles 행의 candle_acc_trade_price 평균.
- 기준을 넘게 만든 그 거래는 REJECTED로 기록하고 차단을 시작한다.
- `measured_value`는 **% 단위 숫자**로 저장한다. 급등락은 변화율(예 -15.48), 거래량은 7일 평균 대비 증가율(예 21.40), 차단은 누적 ÷ 7일 평균 거래대금(예 1.42).
- 모든 시각은 **KST**, 시간대 없는 DATETIME으로 저장 (DB 세션 time_zone '+09:00').
- 대시보드 "주간" = 최근 7일(오늘 포함). 로그인은 없다 (처리한 사람 기본값 `진성현` = 화면 코드의 ME, 환경변수 DEFAULT_ASSIGNEE).
- 알림 처리 기한 `due_at` = 발생 + 30분(SLA_MINUTES). SLA 목표 95%(SLA_TARGET).
- 오탐률 = 오탐 종결 ÷ (조치 완료 + 오탐 종결). SLA 준수율 = 기한 안 종결 ÷ (종결됐거나 기한 지난 알림).
- 사건 = 같은 종목·같은 날 알림 2건 이상 (사건 목록 조회 때 자동 생성).

## DB
- 기준 파일: `db/schema.sql`, `db/seed.sql` (DB 이름 `coin_alert`, 팀원 작성). 백엔드는 이 스키마를 그대로 쓴다.
- tickers (market, collected_at), daily_candles (market, candle_date_kst), dummy_tickers (market, collected_at), dummy_prices (market) UNIQUE/PK → `INSERT ... ON DUPLICATE KEY UPDATE`.
- 예전 DB에 더미 테이블·`trades` 더미 컬럼(dummy_price, dummy_change_rate, dummy_level)이 없으면 detector가 시작할 때 추가한다 (`detector/migrate.py`, DDL은 schema.sql과 같게 유지).
- 알림 처리: alerts.status·staff_id·closed_at·memo를 쓰고, 처리 이력은 `alert_history`, 사건은 `cases` 테이블(백엔드가 schema.sql에 추가).
- MariaDB 클라이언트로 seed.sql을 넣을 때는 `--default-character-set=utf8mb4`를 붙여야 한글이 안 깨진다.

## 빗썸 API (https://api.bithumb.com, 인증 없음)
- `GET /v1/ticker?markets=KRW-BTC,KRW-ETH,KRW-DOGE`: trade_price, prev_closing_price(KST 0시), signed_change_rate
- `GET /v1/candles/days?market=X&count=9`: 최신순. [0] 오늘(제외), [1] 전날, [2]~[8] 7일 평균
- 종목: KRW-BTC, KRW-ETH, KRW-DOGE (환경변수 MARKETS로 변경 가능)

## 폴더
- `collector/`: 시세 수집 + 급등락·거래량 알림. 쿠버네티스에서는 `loop`를 Deployment 1개로 상시 실행 (1초 현재가, 1분 저장·판정, 매일 00:05 이후 daily).
- `detector/`: FastAPI. 거래 접수(차단 판정) + 대시보드 조회 API. Deployment + HPA 대상.
- `run_backend.py`: 로컬에서 detector + collector를 한 번에 실행
- `prices/`: 예전 가격 파일 폴더 (지금은 안 씀. 현재가는 DB `latest_prices`)
- `terraform/`: AWS 인프라 (이 레포 = CI 레포). `scripts/infra.py`: apply·github-vars·destroy. `github/`: GitHub Actions 파일 (`.github/`로 옮겨서 사용)
- CD 레포는 따로: `chooiie66/mini_project_01_cd` (PC에서는 옆 폴더 `mini_project_01_cd`). k8s·argocd·monitoring·`scripts/cd.py`
- ECR 이름: dashboard / detector / collector. CI → CD 태그 커밋용 PAT 시크릿 이름: `CD_REPO_TOKEN`
- `dummy/`: 실시간 더미 생성기(live_dummy.py, 서버 API만 사용), 더미 사용자(seed_users.py, 로컬용), Locust 부하 테스트(locustfile.py)
- `db/`: 스키마 (팀원 담당)
- `API/`: 팀이 받아 둔 실제 과거 데이터 CSV. **수정 금지**

## detector API
- **대시보드(`dashboard/`)가 기준이다.** 주소·필드는 `dashboard/js`가 기대하는 모양에 맞춘다. 전체 명세는 `docs/api.md`.
- 대시보드 API는 `detector/dashboard.py`, 거래 접수·헬스체크는 `detector/main.py`.
- 로컬에서는 detector가 `dashboard/` 폴더도 서빙한다 → `http://localhost:8000/`으로 화면을 열면 `/api`가 바로 연결된다.
  (화면은 API가 실패하면 조용히 예시 데이터로 바뀌므로, 상단 예시 데이터 표시가 뜨면 연결 실패)
- 주소: `/api/summary`, `/api/markets`, `/api/alerts`(PATCH `/api/alerts/{ALT-0042}`), `/api/alerts/daily`, `/api/alerts/stages`,
  `/api/blocks/active`, `/api/blocks/history`, POST `/api/blocks/{user}/release`, `/api/cases`(PATCH `/api/cases/{CASE-012}`),
  `/api/markets/{market}/history`, `/api/stats`, `/api/infra/status`, POST/GET `/api/trades`, GET `/api/dummy/prices`·`/api/dummy/state`, POST `/api/dummy/prices`·`/api/dummy/reset`(토큰), `/health`, `/health/db`
- 응답 값: 코드값 소문자(`price_up`, `caution`, `open/checking/done/false_positive`), 시각 `"...+09:00"`.
- 모든 응답에 `X-Pod-Name` 헤더(Pod 이름).
- `/api/infra/status`의 HPA·파드: 쿠버네티스 안이면 실제 값(`detector/k8s_status.py`, ServiceAccount `was` 읽기 전용 = CD 레포 `k8s/base/was-rbac.yaml`), 로컬이면 고정값.

## 실행 (Windows cmd 기준)
**한 번에 실행 (로컬)**: 레포 폴더에서 `python run_backend.py` → detector 서버 + collector가 같이 뜬다.
- `--collector loop`(기본, 1분마다 실시간 수집 + 하루 1번 일 캔들) / `demo`(12/5 폭락 3종목을 지금 시각으로 1분치당 1초 재생) / `none`(서버만)
- **현재가 `latest_prices` (DB)**: loop가 1초마다 빗썸 현재가를 쓰고, `/api/markets`가 그 값을 그대로 보여 준다 (대시보드 시세 카드 1초 갱신, `source: LIVE`). 10초 넘게 안 바뀌면 DB의 마지막 1분 시세. 급등락 알림은 더미 1분 이력(`dummy_tickers`) 기준, 차단 판정은 더미 가격(`dummy_prices`) 기준. 그래서 시세 카드 단계(실제)와 알림 단계(더미)는 다를 수 있다.
- DB_PASSWORD가 없거나 한글이면 비밀번호를 물어본다. DB·테이블이 없으면 schema.sql·seed.sql을 자동 적용한다.
- 화면 http://localhost:8000/ , 종료 Ctrl+C (둘 다 꺼짐)
- 쿠버네티스에서는 쓰지 않는다 (detector = Deployment + HPA, collector = Deployment 1개 고정. Pod가 늘 때 수집기가 같이 늘면 중복 수집).

각각 따로 실행할 때:
```
set DB_HOST=localhost& set DB_USER=root& set DB_PASSWORD=...& set DB_NAME=coin_alert

cd collector
pip install -r requirements.txt
python main.py fetch                & rem DB 없이 빗썸 호출 결과만 출력 (연결 확인용)
python main.py tick                 & rem 실제 빗썸 1회 수집 + DB 저장
python main.py daily                & rem 일 캔들 + 거래량 판정
python main.py loop                 & rem 1초마다 현재가 → DB latest_prices, 1분마다 tickers 저장 (급등락 판정은 더미 가격으로 detector가)
python main.py load-daily-csv --csv "..\API\KRW-BTC전일종가,누적 거래대금,누적 거래량.csv" --market KRW-BTC
python main.py replay --csv "..\API\KRW-DOGE_분별데이터.csv" --market KRW-DOGE --date 2026-12-05 --time yesterday
python main.py replay --csv "..\API\KRW-DOGE_분별데이터.csv" --market KRW-DOGE --date 2026-12-05 --time live --speed 1
python -m unittest discover tests

cd ..\detector
pip install -r requirements.txt
python -m uvicorn main:app --reload --port 8000   & rem 화면 http://localhost:8000/ , 문서 /docs
python -m unittest tests.test_api   & rem 테스트 DB에서만 (거래·차단 데이터를 지움)

cd ..\dummy
pip install -r requirements.txt
python seed_users.py --count 100                                     & rem user_001~user_100 (user_id 1~100)
python generate_trades.py --api http://localhost:8000 --rate 2      & rem user 1~3이 큰손 → 몇 번 거래하면 차단
locust -f locustfile.py --host http://localhost:8000                 & rem http://localhost:8089 에서 사용자 수 지정
```
- 거래 금액은 /api/markets의 실제 7일 평균 일 거래대금 기준 비율로 정한다. 일반 사용자 0.0001%~0.01%, 큰손 0.2%~0.4%, Locust 거래 0.0001%~0.001%.
- Locust는 대시보드 화면이 부르는 API 위주(첫 화면 묶음 5 : 알림 3 : 통계 2 : 시세 2 : 거래 1)이고, 끝나면 응답 Pod별 요청 수를 출력한다.
replay `--time`: original(CSV 시각 그대로) / yesterday(날짜만 어제로, 테스트용: 항상 최근 7일에 들어감) / end-now(그날 마지막 1분 = 지금, 미래 시각 없음) / live(처리 순간의 현재 시각, 시연용).

검증 결과 (실제 12/5 데이터 replay): BTC 주의 -8.74% → 경고 -15.48%, ETH 주의 -8.10% → 경고 -15.36%,
DOGE 주의 -10.56% → 경고 -17.52% → 위험 -20.07%. 다시 돌려도 알림은 늘지 않는다.
차단: BTC 7일 평균 일 거래대금 약 1,668억 원 → 기준 약 16.7억 원.

## 아직 정하지 않은 것 (임의로 정하지 말고 담당자에게 물어볼 것)
- 차단 알림 단계 라벨(현재 임시로 DANGER, `detector/blocking.py`의 BLOCK_ALERT_LEVEL)
- 차단 해제 직후 재차단 (통과된 당일 누적이 그대로라 작은 거래로도 다시 걸릴 수 있음)
- 기준을 넘긴 거래 자체를 거절할지 통과시킬지 (현재 거절)
