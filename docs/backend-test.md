# 백엔드 기능 확인 순서 (로컬, API 폴더 CSV 실제 데이터)

Windows cmd 기준. 위에서부터 그대로 실행한다. 각 단계의 "기대 결과"와 다르면 멈추고 출력을 공유한다.

- 창 A: 명령 실행용 / 창 B: 서버용 (4단계에서 연다)
- `1234` 자리에는 각자 MySQL root 비밀번호를 넣는다 (`&` 앞에 공백 넣지 말 것)
- 시각은 12/5(실제 폭락일) 데이터 기준이라, 대시보드의 "오늘" 카드에는 3단계 알림이 안 잡히는 게 정상이다

## 목차
| 단계 | 확인하는 기능 | 기대 결과 |
|---|---|---|
| [0](#0-준비-창-a) | DB 비우고 새로 만들기 | 에러 없음 |
| [1](#1-판정-규칙-단위-테스트-창-a) | 판정 규칙 단위 테스트 | 6개 OK |
| [2](#2-일-캔들-csv-넣기--차단-기준-7일-평균-창-a) | 일 캔들 CSV 넣기 | 종목마다 7개 (12/1~12/7) |
| [3](#3-급등락-알림-125-1분-데이터-재생-창-a) | 급등락 알림 (12/5 재생) | 알림 7건, 다시 돌려도 안 늘어남 |
| [4](#4-서버-실행-창-b-새로-열기) | 서버 실행 (창 B) | `Uvicorn running` |
| [5](#5-조회-api-확인-브라우저) | 조회 API 7개 | BTC 차단 기준 16.68억, 알림 7건, 주의 3·경고 3·위험 1 |
| [6](#6-더미-사용자-창-a) | 더미 사용자 | 100명 |
| [7](#7-이상거래-차단-창-a-위에서부터-순서대로) | 이상거래 차단 (curl 4번) | 10억 통과 → 7억 더 하면 차단 → 차단 중 거절 → 다른 사용자는 통과 |
| [8](#8-더미-거래-생성기-창-a-30초) | 더미 거래 생성기 30초 | 큰손 1~3명 차단 |
| [9](#9-선택-부하-테스트-locust-창-a-20초) | Locust (선택) | 실패 0 |
| [10](#10-실제-빗썸-api-창-a-마지막에) | 실제 빗썸 (fetch, daily, tick) | 거래량 판정, 실시간 시세 |

---

## 0. 준비 (창 A)
```
set PATH=%PATH%;C:\Program Files\MySQL\MySQL Server 8.0\bin
set DB_USER=root& set DB_PASSWORD=1234& set DB_NAME=coin_alert
cd C:\Users\김석진\Desktop\AI_data_engineer_workspace\mini_project_01
```
DB를 비우고 새로 만든다 (이전 테스트 데이터 삭제).
```
mysql -u root -p -e "DROP DATABASE IF EXISTS coin_alert"
mysql -u root -p --default-character-set=utf8mb4 < db\schema.sql
mysql -u root -p --default-character-set=utf8mb4 < db\seed.sql
```
**기대 결과**: 에러 없음.

## 1. 판정 규칙 단위 테스트 (창 A)
```
cd collector
python -m pip install -r requirements.txt
python -m unittest discover tests
```
**기대 결과**: `Ran 6 tests ... OK` (8·15·20% 단계, 2회 연속, 거래량 +20%)

## 2. 일 캔들 CSV 넣기 → 차단 기준 7일 평균 (창 A)
```
python main.py load-daily-csv --csv "..\API\KRW-BTC전일종가,누적 거래대금,누적 거래량.csv" --market KRW-BTC
python main.py load-daily-csv --csv "..\API\KRW-ETH전일종가,누적 거래대금,누적 거래량.csv" --market KRW-ETH
python main.py load-daily-csv --csv "..\API\KRW-DOGE전일종가,누적 거래대금,누적 거래량.csv" --market KRW-DOGE
```
**기대 결과**: 종목마다 `일 캔들 7개 적재: 2026-12-01 ~ 2026-12-07`

## 3. 급등락 알림: 12/5 1분 데이터 재생 (창 A)
```
python main.py replay --csv "..\API\KRW-BTC_분별데이터.csv" --market KRW-BTC --date 2026-12-05
python main.py replay --csv "..\API\KRW-ETH_분별데이터.csv" --market KRW-ETH --date 2026-12-05
python main.py replay --csv "..\API\KRW-DOGE_분별데이터.csv" --market KRW-DOGE --date 2026-12-05
```
**기대 결과**: 알림 7건
| 종목 | 주의 (±8%) | 경고 (±15%) | 위험 (±20%) |
|---|---|---|---|
| BTC | -8.74% | -15.48% | - |
| ETH | -8.10% | -15.36% | - |
| DOGE | -10.56% | -17.52% | -20.07% |

중복 방지 확인: DOGE를 한 번 더 실행한다.
```
python main.py replay --csv "..\API\KRW-DOGE_분별데이터.csv" --market KRW-DOGE --date 2026-12-05
```
**기대 결과**: `재생 시작` → `재생 완료`만 나오고 `알림 생성`은 없음.

## 4. 서버 실행 (창 B, 새로 열기)
```
set DB_USER=root& set DB_PASSWORD=1234& set DB_NAME=coin_alert
cd C:\Users\김석진\Desktop\AI_data_engineer_workspace\mini_project_01\detector
python -m pip install -r requirements.txt
python -m uvicorn main:app --port 8000
```
**기대 결과**: `Uvicorn running on http://127.0.0.1:8000`. 이 창은 그대로 둔다.

## 5. 조회 API 확인 (브라우저)
| 주소 | 기대 결과 |
|---|---|
| http://localhost:8000/health/db | `"status": "ok"` |
| http://localhost:8000/api/markets | BTC `avg_trade_price_7d` ≈ 166,840,574,916 / `block_threshold` ≈ 1,668,405,749 (16.7억). ETH 기준 ≈ 5.79억, DOGE ≈ 0.76억. 시세는 12/5 23:59 CSV 값 |
| http://localhost:8000/api/alerts | `"total": 7`, `alert_code` ALT-0001~0007 |
| http://localhost:8000/api/stats/levels | `CAUTION 3, WARNING 3, DANGER 1` |
| http://localhost:8000/api/stats/daily | 12/5 `PRICE_DOWN 7`, 나머지 날 0 (12/5~12/11, 7일) |
| http://localhost:8000/api/markets/KRW-DOGE/tickers?minutes=1440 | 12/5 00:00 ~ 23:59 1분 시세 목록 |
| http://localhost:8000/api/dashboard/summary | `alerts_this_week 7`, `alerts_today 0` |

## 6. 더미 사용자 (창 A)
```
cd ..\dummy
python -m pip install requests PyMySQL
python seed_users.py --count 100
```
**기대 결과**: `더미 사용자 100명 준비 (새로 추가 100명)`

## 7. 이상거래 차단 (창 A, 위에서부터 순서대로)
BTC 차단 기준 16.68억 원 (7일 평균 1,668억의 1%).

① user_001이 BTC 10억 → 통과 (기준의 약 60%)
```
curl -X POST http://localhost:8000/api/trades -H "Content-Type: application/json" -d "{\"user_id\":1,\"market\":\"KRW-BTC\",\"ask_bid\":\"BID\",\"trade_amount\":1000000000}"
```
**기대 결과**: `"status":"ACCEPTED"`, `"ratio_pct":0.5994`

② user_001이 BTC 7억 더 → 누적 17억, 차단 시작
```
curl -X POST http://localhost:8000/api/trades -H "Content-Type: application/json" -d "{\"user_id\":1,\"market\":\"KRW-BTC\",\"ask_bid\":\"BID\",\"trade_amount\":700000000}"
```
**기대 결과**: `"status":"REJECTED"`, `"message":"user_001의 거래가 차단되었습니다."`, `"ratio_pct":1.0189`

③ 차단 중에 다른 종목 1만 원 → 거절
```
curl -X POST http://localhost:8000/api/trades -H "Content-Type: application/json" -d "{\"user_id\":1,\"market\":\"KRW-ETH\",\"ask_bid\":\"BID\",\"trade_amount\":10000}"
```
**기대 결과**: `"status":"REJECTED"`, `"reject_reason":"차단 중 (HH:MM:SS까지)"` (②의 10분 뒤 시각)

④ 다른 사용자는 영향 없음
```
curl -X POST http://localhost:8000/api/trades -H "Content-Type: application/json" -d "{\"user_id\":2,\"market\":\"KRW-DOGE\",\"ask_bid\":\"ASK\",\"trade_amount\":50000000}"
```
**기대 결과**: `"status":"ACCEPTED"`, `"ratio_pct":0.6598`

⑤ 브라우저 확인
| 주소 | 기대 결과 |
|---|---|
| http://localhost:8000/api/blocks?active=true | user_001, KRW-BTC, `today_amount` 1,700,000,000, `is_active: true` |
| http://localhost:8000/api/alerts?alert_type=BLOCK | ALT-0008, BLOCK, `measured_value` 1.0189 |
| http://localhost:8000/api/dashboard/summary | `alerts_today 1`, `blocked_users_now 1` |
| http://localhost:8000/api/trades | 방금 보낸 4건 (ACCEPTED 2, REJECTED 2) |

⑥ (선택) ② 기준 10분 뒤 ③을 다시 보내면 `ACCEPTED`.

## 8. 더미 거래 생성기 (창 A, 30초)
```
python generate_trades.py --rate 10 --duration 30 --seed 1
```
**기대 결과**: `[차단] user_00X의 거래가 차단되었습니다.`가 1~3줄 (큰손 user 1~3), 마지막에 `결과: {'ACCEPTED': 약 290, 'REJECTED': 십여 건}`. 차단 건수는 실행마다 조금씩 다르다.

## 9. (선택) 부하 테스트 Locust (창 A, 20초)
```
python -m pip install locust==2.48.0
python -m locust -f locustfile.py --host http://localhost:8000 --headless -u 30 -r 10 -t 20s --only-summary
```
**기대 결과**: 표의 `# fails`가 0. (Python 3.15에서 locust 설치가 실패하면 건너뛴다)

## 10. 실제 빗썸 API (창 A, 마지막에)
CSV에는 일 캔들이 7일치뿐이라 거래량 급증(9일치 필요)은 실제 API로 확인한다.
이 단계부터 7일 평균이 최근 실제 값으로 바뀌므로 7단계 숫자와 달라지는 게 정상이다.
```
cd ..\collector
python main.py fetch
python main.py daily
python main.py tick
```
**기대 결과**
- `fetch`: 현재가 3종목 표 + 종목별 `전날(날짜) 거래량 / 7일 평균 (±%)`
- `daily`: 종목별 거래량 로그 3줄. +20% 이상인 종목만 `알림 생성: ... VOLUME INFO`
- `tick`: 현재가 3종목 표 + `tick 완료`
- 브라우저 http://localhost:8000/api/markets 의 시세가 지금 시각 실제 값(`source: API`)으로 바뀜

## 끝
- 서버 종료: 창 B에서 Ctrl+C
- `detector/tests/test_api.py`는 거래·차단 데이터를 지우므로 이 순서에서는 돌리지 않는다
