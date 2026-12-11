# 백엔드 기능 확인 순서 (로컬, API 폴더 CSV 실제 데이터)

Windows cmd 기준. 위에서부터 그대로 실행한다. 각 단계의 "기대 결과"와 다르면 멈추고 출력을 공유한다.

- 창 A: 명령 실행용 / 창 B: 서버용 (4단계에서 연다)
- `1234` 자리에는 각자 MySQL root 비밀번호를 넣는다 (`&` 앞에 공백 넣지 말 것)
- `C:\...\mini_project_01` 자리에는 각자 레포 폴더 경로를 넣는다
- 3단계에서 12/5(실제 폭락일) 1분 데이터를 **날짜만 어제로 바꿔서** 넣는다. 언제 해도 '최근 7일'에 들어가고 결과가 같다. 그래서 알림은 "어제"로 보이고, "오늘" 숫자는 0인 게 정상이다
- 각 단계의 기대 결과는 이 순서를 처음부터 그대로 했을 때 기준이다. 중간부터 하거나 순서를 바꾸면 번호·건수가 달라진다
- **처음이면 아래 "PC 준비"부터** 한다. pull 받은 팀원도 똑같이 한다.

## 목차
| 단계 | 확인하는 기능 | 기대 결과 |
|---|---|---|
| [준비](#pc-준비-처음-한-번-팀원-공통) | MySQL·Python·패키지·환경변수 (처음 한 번) | `sc query MySQL80` RUNNING, `mysql --version` 나옴 |
| [0](#0-준비-창-a) | DB 비우고 새로 만들기 | 에러 없음 |
| [1](#1-판정-규칙-단위-테스트-창-a) | 판정 규칙 단위 테스트 | 6개 OK |
| [2](#2-일-캔들-csv-넣기--차단-기준-7일-평균-창-a) | 일 캔들 CSV 넣기 | 종목마다 7개 (12/1~12/7) |
| [3](#3-급등락-알림-125-1분-데이터를-어제-날짜로-재생-창-a) | 급등락 알림 (12/5 데이터를 어제 날짜로 재생) | 알림 7건, 다시 돌려도 안 늘어남 |
| [4](#4-서버-실행-창-b-새로-열기) | 서버 실행 (창 B) | `Uvicorn running` |
| [5](#5-대시보드-화면--조회-api-확인-브라우저) | 대시보드 화면 + 조회 API | 예시 데이터 표시 없음, 알림 7건, 주의 3·경고 3·위험 1, 사건 3건 |
| [6](#6-더미-사용자-창-a) | 더미 사용자 | 100명 |
| [7](#7-이상거래-차단-창-a-위에서부터-순서대로) | 이상거래 차단 (더미 가격 넣고 curl 4번) | 더미 위험 단계 DOGE: 5천만 통과 → 3천만 더 하면 차단 → 차단 중 거절 / 더미 경고 단계 BTC: 1% 넘어도 통과 |
| [7-1](#7-1-화면에서-처리-기능-브라우저) | 화면에서 처리 (상태 변경·사건 종결·수동 해제) | 새로고침해도 남아 있음 |
| [8](#8-더미-거래-생성기-창-a-30초) | 더미 거래 생성기 30초 | 더미 위험 단계 DOGE에서 큰손 1~2명 차단 |
| [9](#9-선택-부하-테스트-locust-창-a-20초) | Locust (선택) | 실패 0 |
| [10](#10-실제-빗썸-api-창-a-마지막에) | 실제 빗썸 (fetch, daily, tick) | 거래량 판정, 실시간 시세 |


## PC 준비 (처음 한 번, 팀원 공통)

### ① 레포 받기
```
git pull
```
레포 폴더에 `collector`, `detector`, `dashboard`, `dummy`, `db`, `API` 폴더가 있으면 된다.

### ② MySQL 8.0 **Server** 설치·실행
MySQL Workbench나 MySQL Shell만으로는 안 된다. **Server**가 있어야 한다.
```
sc query MySQL80
```
- `STATE : 4 RUNNING` → 됐다. ③으로.
- `STOPPED` → 관리자 cmd에서 `net start MySQL80`
- 서비스가 없다 / `시스템 오류 2` → Server가 없거나 지워진 상태. MySQL Installer → **Add** → `MySQL Server 8.0.xx - X64` 설치
  - Config Type `Development Computer`, Port `3306`, 인증 기본값(Strong Password), root 비밀번호 정하기, 서비스 이름 `MySQL80`
  - 망가진 서비스가 남아 있어서 설치가 막히면 관리자 cmd에서 `sc delete MySQL80` 후 다시 설치

`mysql` 명령을 쓰려면 창마다 PATH를 넣는다 (8.4로 설치했으면 숫자만 바꾼다).
```
set PATH=%PATH%;C:\Program Files\MySQL\MySQL Server 8.0\bin
mysql --version
```
매번 넣기 싫으면: Windows 검색 "시스템 환경 변수 편집" → 환경 변수 → 사용자 변수 `Path` → 새로 만들기에 위 폴더 추가 → cmd 새로 열기.

### ③ Python 3.10 이상 + 패키지
```
python --version
cd C:\...\mini_project_01
python -m pip install -r collector\requirements.txt -r detector\requirements.txt
```
- `pip` 대신 **`python -m pip`**를 쓴다. 사용자 폴더 이름이 한글이면 `pip.exe`가 `Fatal error in launcher`로 실패할 수 있다.
- uvicorn도 `python -m uvicorn`으로 실행한다 (같은 이유).

### ④ 창을 새로 열 때마다
```
set DB_USER=root& set DB_PASSWORD=1234& set DB_NAME=coin_alert
```
- `1234`는 예시. 실제 root 비밀번호를 넣는다. 한글이나 예시 글자를 그대로 두면 `UnicodeEncodeError: 'latin-1'` 에러가 난다.
- MySQL이 다른 PC·포트면 `set DB_HOST=주소& set DB_PORT=포트`도 넣는다 (기본 localhost:3306).

### ⑤ 예전에 DB를 만든 적이 있으면
0단계가 DB를 지우고 새로 만든다 (새 테이블 `alert_history`, `cases` 포함). 데이터를 지우기 싫으면 0단계 대신 아래만 실행해도 된다 (없는 테이블만 추가).
```
mysql -u root -p --default-character-set=utf8mb4 < db\schema.sql
```

### 자주 나는 에러
| 증상 | 원인 | 해결 |
|---|---|---|
| `'mysql'은(는) 내부 또는 외부 명령...이 아닙니다` | PATH 없음 | ②의 `set PATH=...` |
| `Failed to connect to MySQL at 127.0.0.1:3306` (Workbench) / `Can't connect to MySQL server` | MySQL 서버 꺼짐·미설치 | ② `sc query MySQL80` |
| `시스템 오류 2이(가) 생겼습니다` (`net start MySQL80`) | 서비스만 남고 Server 파일이 없음 | ② Server 다시 설치 |
| `Access denied for user 'root'` | 비밀번호 틀림 | ④ `DB_PASSWORD` 확인 |
| `UnicodeEncodeError: 'latin-1' codec` | `DB_PASSWORD`에 한글·예시 글자 | ④ 실제 비밀번호로 |
| `Fatal error in launcher: Unable to create process` | `pip.exe` 경로 문제 | `python -m pip ...` |
| `Unknown database 'coin_alert'` / `Table ... doesn't exist` | 스키마 안 넣음 | 0단계 또는 ⑤ |
| `ModuleNotFoundError: No module named 'fastapi'` 등 | 패키지 없음 | ③ |
| `ModuleNotFoundError: No module named 'blocking'` 등 | 실행 위치가 다름 | `detector` 폴더 안에서 `python -m uvicorn main:app` |
| 화면 위에 예시 데이터 표시가 뜸 | 화면이 API에 연결 안 됨 | `http://localhost:8000/`로 열었는지, 창 B 서버가 켜져 있는지 확인 |
| 한글 종목명이 `ë¹„íŠ¸...`처럼 깨짐 | seed.sql을 utf8mb4 없이 넣음 | 0단계를 `--default-character-set=utf8mb4` 붙여서 다시 |

---

## 0. 준비 (창 A)
```
set PATH=%PATH%;C:\Program Files\MySQL\MySQL Server 8.0\bin
set DB_USER=root& set DB_PASSWORD=1234& set DB_NAME=coin_alert
cd C:\...\mini_project_01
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

## 3. 급등락 알림: 12/5 1분 데이터를 어제 날짜로 재생 (창 A)
`--time yesterday`: 가격·변화율은 12/5 실제 값 그대로, 저장 날짜만 어제로 바꾼다 (시각은 그대로).
날짜를 안 바꾸면 12/12부터는 12/5가 대시보드의 '최근 7일'에서 빠져서 화면이 비어 보인다.
```
python main.py replay --csv "..\API\KRW-BTC_분별데이터.csv" --market KRW-BTC --date 2026-12-05 --time yesterday
python main.py replay --csv "..\API\KRW-ETH_분별데이터.csv" --market KRW-ETH --date 2026-12-05 --time yesterday
python main.py replay --csv "..\API\KRW-DOGE_분별데이터.csv" --market KRW-DOGE --date 2026-12-05 --time yesterday
```
**기대 결과**: 알림 7건 (괄호는 어제 날짜의 시각)
| 종목 | 주의 (±8%) | 경고 (±15%) | 위험 (±20%) |
|---|---|---|---|
| BTC | -8.74% (07:47) | -15.48% (21:07) | - |
| ETH | -8.10% (07:55) | -15.36% (21:50) | - |
| DOGE | -10.56% (07:47) | -17.52% (08:07) | -20.07% (21:24) |

중복 방지 확인: DOGE를 한 번 더 실행한다.
```
python main.py replay --csv "..\API\KRW-DOGE_분별데이터.csv" --market KRW-DOGE --date 2026-12-05 --time yesterday
```
**기대 결과**: `재생 시작` → `재생 완료`만 나오고 `알림 생성`은 없음.

## 4. 서버 실행 (창 B, 새로 열기)
```
cd C:\...\mini_project_01
set DUMMY_MAX_AGE_SEC=3600
python run_backend.py --collector none
```
- `set DUMMY_MAX_AGE_SEC=3600`: 7단계에서 더미 가격을 손으로 1번만 넣고 curl을 보내므로, 더미 가격을 1시간 동안 유효하게 한다. 평소(더미 생성기가 1초마다 씀)에는 넣지 않는다 (기본 10초).
- 비밀번호를 물으면 MySQL root 비밀번호를 넣는다 (입력해도 화면에 안 보임). `set DB_PASSWORD=...`를 해 둔 창이면 안 묻는다.
- `--collector none`: 서버만 켠다. 실시간 수집(기본값)을 켜면 3단계에서 넣은 12/5 시세가 지금 시세로 덮여서 5·7단계 결과가 달라진다.

**기대 결과**: `[run_backend] DB 준비 완료` → `[detector] ... Uvicorn running on http://127.0.0.1:8000`. 이 창은 그대로 둔다 (종료는 Ctrl+C).

> detector가 레포의 `dashboard/` 폴더를 같이 보여 준다. 화면은 `http://localhost:8000/`로 연다 (index.html을 파일로 열면 API가 연결 안 되고 예시 데이터가 뜬다).

## 5. 대시보드 화면 + 조회 API 확인 (브라우저)
먼저 화면: **http://localhost:8000/**
- 화면 위쪽에 **예시 데이터 표시가 없어야** 한다 (있으면 API 연결 실패 → 창 B 에러 확인)
- 시세 카드: 비트코인 59,229,000원 -15.54% 경고 / 이더리움 1,807,000원 -15.40% 경고 / 도지코인 59.72원 -21.26% 위험 (12/5 23:59 값)
- 최근 알림 7건 (ALT-0001~0007, 전부 미처리), 단계별 분포 주의 3·경고 3·위험 1·거래량 0, 일별 그래프는 어제만 7
- 상단 카드: 이번 주 알림 7건, 차단된 사용자 0명, 오탐률 0%, SLA 준수율 0% (어제 알림이 처리 기한 30분을 넘겼는데 미처리라서. 정상)
- 사건 메뉴: 3건 (BTC 2건, ETH 2건, DOGE 3건 묶음)

API로도 확인한다.
| 주소 | 기대 결과 |
|---|---|
| http://localhost:8000/health/db | `"status": "ok"` |
| http://localhost:8000/api/markets | `name` 비트코인, `stage` warning, `block_threshold` ≈ 1,668,405,749 (16.7억). ETH ≈ 5.79억, DOGE ≈ 0.76억 |
| http://localhost:8000/api/alerts | 배열 7건, `alert_id` ALT-0004(최신) ~ ALT-0001, `status` 전부 open |
| http://localhost:8000/api/alerts/stages | `{"caution":3, "warning":3, "danger":1, "volume":0}` |
| http://localhost:8000/api/alerts/daily | 7일치, 어제만 `count` 7, 나머지 0 |
| http://localhost:8000/api/cases | CASE-001(BTC)·002(DOGE)·003(ETH) |
| http://localhost:8000/api/markets/KRW-BTC/history | 7일치. 어제: 시가 70,126,000 · 종가 59,229,000 · 거래량 0(그날 일 캔들 없음). CSV 일 캔들(12/1~12/7)이 최근 7일에 드는 날만 값이 있고 나머지는 0(화면: 미수집) |
| http://localhost:8000/api/summary | `week_alerts` 7, `alerts_today` 0, `sla_rate` 0 |

## 6. 더미 사용자 (창 A)
```
cd ..\dummy
python -m pip install requests PyMySQL
python seed_users.py --count 100
```
**기대 결과**: `더미 사용자 100명 준비 (새로 추가 100명)`

## 7. 이상거래 차단 (창 A, 위에서부터 순서대로)
**규칙: 더미 가격이 위험 단계(±20%)인 종목에서** 당일 누적 거래대금이 그 종목 7일 평균 일 거래대금의 1% 이상이면 그 사용자 거래 10분 차단.
종목 단계는 실제 시세가 아니라 **더미 가격**(DB `dummy_prices`)으로 정한다. 평소에는 더미 생성기가 1초마다 쓰지만, 여기서는 손으로 1번 넣는다.
DOGE 차단 기준 75,775,342원 (약 0.76억, 7일 평균 76억의 1%).

⓪ 더미 가격 넣기: DOGE -21.5% (위험), BTC -16.5% (경고), ETH 없음
```
mysql -u root -p coin_alert -e "SET time_zone='+09:00'; INSERT INTO dummy_prices (market,dummy_price,prev_closing_price,change_rate,level,updated_at) VALUES ('KRW-DOGE',785,1000,-0.215,'DANGER',NOW()),('KRW-BTC',835,1000,-0.165,'WARNING',NOW()) ON DUPLICATE KEY UPDATE dummy_price=VALUES(dummy_price),prev_closing_price=VALUES(prev_closing_price),change_rate=VALUES(change_rate),level=VALUES(level),updated_at=NOW()"
```
확인: http://localhost:8000/api/dummy/prices → DOGE `level` DANGER, BTC WARNING, `fresh` true.
(판정은 비율만 보므로 예시 가격 1000은 실제 가격과 달라도 된다. 4단계에서 `DUMMY_MAX_AGE_SEC=3600`을 안 했으면 10초 뒤 `fresh` false가 되고 차단이 안 된다)

① user_001이 DOGE 5천만 → 통과 (기준의 약 66%)
```
curl -X POST http://localhost:8000/api/trades -H "Content-Type: application/json" -d "{\"user_id\":1,\"market\":\"KRW-DOGE\",\"ask_bid\":\"BID\",\"trade_amount\":50000000}"
```
**기대 결과**: `"status":"ACCEPTED"`, `"ratio_pct":0.6598`, `"market_level":"DANGER"`, `"dummy_change_pct":-21.5`

② user_001이 DOGE 3천만 더 → 누적 8천만, 차단 시작
```
curl -X POST http://localhost:8000/api/trades -H "Content-Type: application/json" -d "{\"user_id\":1,\"market\":\"KRW-DOGE\",\"ask_bid\":\"BID\",\"trade_amount\":30000000}"
```
**기대 결과**: `"status":"REJECTED"`, `"message":"user_001의 거래가 차단되었습니다."`, `"ratio_pct":1.0558`, `"reject_reason":"대량 거래 차단 (더미 가격 위험 단계 -21.50%, 당일 누적 80,000,000원 ≥ 기준 75,775,342원)"`

③ 차단 중에 다른 종목 1만 원 → 거절
```
curl -X POST http://localhost:8000/api/trades -H "Content-Type: application/json" -d "{\"user_id\":1,\"market\":\"KRW-ETH\",\"ask_bid\":\"BID\",\"trade_amount\":10000}"
```
**기대 결과**: `"status":"REJECTED"`, `"reject_reason":"차단 중 (HH:MM:SS까지)"` (②의 10분 뒤 시각)

④ 다른 사용자가 **더미 경고 단계** BTC에서 20억 → 1%를 넘어도 통과
```
curl -X POST http://localhost:8000/api/trades -H "Content-Type: application/json" -d "{\"user_id\":2,\"market\":\"KRW-BTC\",\"ask_bid\":\"BID\",\"trade_amount\":2000000000}"
```
**기대 결과**: `"status":"ACCEPTED"`, `"ratio_pct":1.1987`, `"market_level":"WARNING"` (BTC 기준 16.68억보다 크지만 위험 단계가 아니라서 통과)

⑤ 브라우저 확인
| 주소 | 기대 결과 |
|---|---|
| http://localhost:8000/api/blocks/active | user_001, KRW-DOGE, `ratio_pct` 1.06, `blocked_until` = ②의 10분 뒤 |
| http://localhost:8000/api/alerts?type=block | ALT-0008, `value` "1.06%", `stage` danger, `rule` "user_001: 더미 가격이 위험 단계(±20%)인 종목에서 ..." |
| http://localhost:8000/api/summary | `week_alerts` 8, `blocked_users` 1, `blocked_users_now` 1 |
| http://localhost:8000/api/trades | 방금 보낸 4건 (ACCEPTED 2, REJECTED 2), 각 거래에 `dummy_level` |

⑥ (선택) ② 기준 10분 뒤 ③을 다시 보내면 `ACCEPTED`.

## 7-1. 화면에서 처리 기능 (브라우저)
http://localhost:8000/ 에서 한다. 저장했을 때 "저장했어요"가 떠야 한다 (서버 저장 실패면 경고 문구가 뜸).
차단 관리의 수동 해제는 **7단계 ②로부터 10분 안에** 해야 한다. 지났으면 차단이 자동으로 끝나서 진행 중 목록이 비어 있다 (그때는 이력에 `자동 만료`로 보임).

| 메뉴 | 할 일 | 기대 결과 |
|---|---|---|
| 알림 | ALT-0002 클릭 → **확인 중** → **조치 완료** → 메모 입력 후 **메모 저장** | 처리 이력에 확인 시작·조치 완료·메모 추가, 담당자 진성현 |
| 알림 | ALT-0001 → **오탐 종결** | 상단 칩 조치 완료 1·오탐 종결 1 |
| 대시보드 | 새로고침 | 오탐률 50% (오탐 1 ÷ 종결 2) |
| 사건 | CASE-001 → 메모 입력 → **사건 종결** → 확인 | 상태 종결, 담당 진성현 |
| 차단 관리 | 진행 중 차단 user_001 (KRW-DOGE) → **수동 해제** → 해제하기 | 진행 중에서 사라지고, 차단 이력에 `수동 해제` |
| (전부) | 브라우저 새로고침 (F5) | 위 변경이 그대로 남아 있음 (DB에 저장됨) |

수동 해제 후 ③을 다시 보내면 `ACCEPTED`.

## 8. 더미 거래 생성기 (창 A, 30초)
```
python generate_trades.py --rate 10 --duration 30 --seed 1
```
**기대 결과**: `[차단] user_00X의 거래가 차단되었습니다. KRW-DOGE ...`가 1~2줄 (큰손 user 1~3, **더미 가격이 위험 단계인 DOGE에서만** 차단), 마지막에 `결과: {'ACCEPTED': 약 290, 'REJECTED': 십여 건}`. 차단 건수는 실행마다 조금씩 다르다.
7단계 ⓪의 더미 가격(1시간 유효)으로 판정한다. 더미 가격이 없으면 큰손도 전부 통과한다.

## 9. (선택) 부하 테스트 Locust (창 A, 20초)
```
python -m pip install locust==2.48.0
python -m locust -f locustfile.py --host http://localhost:8000 --headless -u 30 -r 10 -t 20s --only-summary
```
**기대 결과**: 표의 `# fails`가 0. (Python 3.15에서 locust 설치가 실패하면 건너뛴다)

## 10. 실제 빗썸 API (창 A, 마지막에)
CSV에는 일 캔들이 7일치뿐이라 거래량 급증(9일치 필요)은 실제 API로 확인한다.
이 단계부터 7일 평균이 최근 실제 값으로 바뀌므로 7단계 숫자와 달라지는 게 정상이다.
`tick` 후에는 종목 단계도 지금 실제 시세 기준으로 바뀐다. 실제로 ±20%인 종목이 없으면 **차단이 일어나지 않는 게 정상**이다 (차단 시연은 0~3단계 CSV 상태에서).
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
- `python run_backend.py`(실시간 수집)로 켜면 `prices/latest.json`이 1초마다 바뀌고, 대시보드 시세 카드도 1초마다 움직인다 (`source: FILE`)

## 끝
- 서버 종료: 창 B에서 Ctrl+C
- 10단계 대신 실시간 수집을 계속 켜 두려면: 창 B를 Ctrl+C로 끄고 `python run_backend.py` (서버 + 1분마다 수집)
- 처음부터 다시 확인하려면 0단계부터 (DB를 지우고 새로 만든다)
- `detector/tests/test_api.py`는 거래·차단 데이터를 지우므로 이 순서에서는 돌리지 않는다
