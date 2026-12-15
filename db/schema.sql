-- =====================================================================
-- 우상향 가즈아!! (3조) - 가상자산 이상거래 상시감시 대시보드 DB
-- DB  : MySQL 8.0 (Amazon RDS)
-- 시간 : 모든 시각은 한국시간(KST) 기준으로 저장
-- 테이블 13개 : markets, tickers, daily_candles, users, trades,
--               staff, alerts, blocks, alert_history, cases,
--               dummy_prices, dummy_tickers, latest_prices
-- 실제 시세(tickers)와 더미 가격(dummy_*)은 따로 저장한다.
--   대시보드 시세 카드·종목 시세 = latest_prices(실제 빗썸 1초)·tickers(실제 1분)
--   급등락 알림 = dummy_tickers(더미 1분) / 이상거래 차단 판정 = dummy_prices(더미)
-- =====================================================================

SET time_zone = '+09:00';

CREATE DATABASE IF NOT EXISTS coin_alert
  DEFAULT CHARACTER SET utf8mb4
  DEFAULT COLLATE utf8mb4_unicode_ci;

USE coin_alert;

-- ---------------------------------------------------------------------
-- 1. markets : 감시 대상 종목 (빗썸 거래 대상 목록 API에서 3종목만)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS markets (
  market       VARCHAR(20)  NOT NULL COMMENT '종목 코드 (KRW-BTC)',
  korean_name  VARCHAR(50)  NOT NULL COMMENT '한글 이름 (비트코인)',
  symbol       CHAR(1)      NOT NULL COMMENT '대시보드 아이콘 글자 (B, E, D)',
  PRIMARY KEY (market)
) COMMENT = '감시 대상 종목';

-- ---------------------------------------------------------------------
-- 2. tickers : 1분 단위 시세 (빗썸 현재가 API + 분별 CSV)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS tickers (
  id                  BIGINT        NOT NULL AUTO_INCREMENT,
  market              VARCHAR(20)   NOT NULL COMMENT '종목 코드',
  trade_price         DECIMAL(20,8) NOT NULL COMMENT '현재가',
  prev_closing_price  DECIMAL(20,8) NOT NULL COMMENT '전일 종가 (KST 0시 기준)',
  signed_change_rate  DECIMAL(10,6) NOT NULL COMMENT '전일 종가 대비 변동률 (0.08 = +8%)',
  level               ENUM('NORMAL','CAUTION','WARNING','DANGER') NOT NULL DEFAULT 'NORMAL'
                      COMMENT '단계 (정상/주의 8%/경고 15%/위험 20%)',
  collected_at        DATETIME      NOT NULL COMMENT '수집 시각 (KST)',
  source              ENUM('API','CSV') NOT NULL DEFAULT 'API' COMMENT '데이터 출처',
  PRIMARY KEY (id),
  UNIQUE KEY uq_tickers_market_time (market, collected_at),
  CONSTRAINT fk_tickers_market FOREIGN KEY (market) REFERENCES markets (market)
) COMMENT = '1분 단위 시세';

-- ---------------------------------------------------------------------
-- 3. daily_candles : 하루 단위 거래대금·거래량 (빗썸 일 캔들 API + 하루 단위 CSV)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS daily_candles (
  id                       BIGINT        NOT NULL AUTO_INCREMENT,
  market                   VARCHAR(20)   NOT NULL COMMENT '종목 코드',
  candle_date_kst          DATE          NOT NULL COMMENT '캔들 날짜 (KST)',
  prev_closing_price       DECIMAL(20,8) NOT NULL COMMENT '전일 종가',
  candle_acc_trade_price   DECIMAL(24,8) NOT NULL COMMENT '그날 누적 거래대금',
  candle_acc_trade_volume  DECIMAL(30,8) NOT NULL COMMENT '그날 누적 거래량',
  PRIMARY KEY (id),
  UNIQUE KEY uq_daily_market_date (market, candle_date_kst),
  CONSTRAINT fk_daily_market FOREIGN KEY (market) REFERENCES markets (market)
) COMMENT = '하루 단위 캔들 (7일 평균 계산용)';

-- ---------------------------------------------------------------------
-- 4. users : 거래 사용자 (더미 데이터는 나중에 추가)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
  user_id    INT          NOT NULL AUTO_INCREMENT,
  user_name  VARCHAR(50)  NOT NULL COMMENT '사용자 이름 (user_123)',
  is_dummy   TINYINT(1)   NOT NULL DEFAULT 1 COMMENT '더미 데이터면 1',
  PRIMARY KEY (user_id),
  UNIQUE KEY uq_users_name (user_name)
) COMMENT = '거래 사용자';

-- ---------------------------------------------------------------------
-- 5. trades : 사용자 거래 기록 (더미 데이터는 나중에 추가)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS trades (
  trade_id       BIGINT        NOT NULL AUTO_INCREMENT,
  user_id        INT           NOT NULL COMMENT '거래한 사용자',
  market         VARCHAR(20)   NOT NULL COMMENT '종목 코드',
  ask_bid        ENUM('ASK','BID') NOT NULL COMMENT 'ASK 매도 / BID 매수',
  trade_amount   DECIMAL(24,8) NOT NULL COMMENT '거래 금액 (원)',
  traded_at      DATETIME      NOT NULL COMMENT '거래 시각 (KST)',
  status         ENUM('ACCEPTED','REJECTED') NOT NULL DEFAULT 'ACCEPTED' COMMENT '통과 / 거절',
  reject_reason  VARCHAR(200)  NULL COMMENT '거절 사유',
  dummy_price        DECIMAL(20,8) NULL COMMENT '판정에 쓴 더미 가격 (없으면 NULL)',
  dummy_change_rate  DECIMAL(10,6) NULL COMMENT '판정에 쓴 더미 가격의 전일 종가 대비 변동률 (-0.215 = -21.5%)',
  dummy_level        ENUM('NORMAL','CAUTION','WARNING','DANGER') NULL COMMENT '판정에 쓴 종목 단계',
  PRIMARY KEY (trade_id),
  KEY idx_trades_user_day (user_id, market, traded_at),
  CONSTRAINT fk_trades_user   FOREIGN KEY (user_id) REFERENCES users (user_id),
  CONSTRAINT fk_trades_market FOREIGN KEY (market)  REFERENCES markets (market)
) COMMENT = '사용자 거래 기록';

-- ---------------------------------------------------------------------
-- 6. staff : 감시 담당자 (대시보드 로그인·담당자 표시)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS staff (
  staff_id    INT          NOT NULL AUTO_INCREMENT,
  staff_name  VARCHAR(50)  NOT NULL COMMENT '담당자 이름',
  role        ENUM('EXCHANGE','REGULATOR') NOT NULL DEFAULT 'EXCHANGE'
              COMMENT '거래소 감시 담당자 / 감독기관 담당자',
  PRIMARY KEY (staff_id)
) COMMENT = '감시 담당자';

-- ---------------------------------------------------------------------
-- 7. alerts : 알림 (시세 급등·급락, 거래량 급증, 대량 거래 차단)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS alerts (
  alert_id        BIGINT        NOT NULL AUTO_INCREMENT COMMENT '화면 표시: #ALT-0042',
  market          VARCHAR(20)   NOT NULL COMMENT '종목 코드',
  user_id         INT           NULL COMMENT '대량 거래 차단 알림일 때만 사용자',
  staff_id        INT           NULL COMMENT '담당자',
  alert_type      ENUM('PRICE_UP','PRICE_DOWN','VOLUME','BLOCK') NOT NULL
                  COMMENT '시세 급등 / 시세 급락 / 거래량 급증 / 대량 거래 차단',
  level           ENUM('INFO','CAUTION','WARNING','DANGER') NOT NULL
                  COMMENT '정보 / 주의 / 경고 / 위험',
  measured_value  DECIMAL(12,4) NOT NULL COMMENT '측정값 (%, 21.40 = 21.40%)',
  status          ENUM('OPEN','CHECKING','RESOLVED','FALSE_POSITIVE') NOT NULL DEFAULT 'OPEN'
                  COMMENT '미처리 / 확인 중 / 조치 완료 / 오탐 종결',
  detected_at     DATETIME      NOT NULL COMMENT '발생(적출) 시각 (KST)',
  due_at          DATETIME      NULL COMMENT '처리 기한',
  closed_at       DATETIME      NULL COMMENT '처리 완료 시각',
  memo            VARCHAR(500)  NULL COMMENT '처리 메모',
  PRIMARY KEY (alert_id),
  KEY idx_alerts_detected (detected_at),
  KEY idx_alerts_status (status),
  CONSTRAINT fk_alerts_market FOREIGN KEY (market)   REFERENCES markets (market),
  CONSTRAINT fk_alerts_user   FOREIGN KEY (user_id)  REFERENCES users (user_id),
  CONSTRAINT fk_alerts_staff  FOREIGN KEY (staff_id) REFERENCES staff (staff_id)
) COMMENT = '알림';

-- ---------------------------------------------------------------------
-- 8. blocks : 차단 기록 (적출 시점부터 10분)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS blocks (
  block_id          BIGINT        NOT NULL AUTO_INCREMENT,
  user_id           INT           NOT NULL COMMENT '차단된 사용자',
  market            VARCHAR(20)   NOT NULL COMMENT '차단을 일으킨 종목',
  alert_id          BIGINT        NOT NULL COMMENT '차단 근거 알림',
  today_amount      DECIMAL(24,8) NOT NULL COMMENT '차단 시점 오늘 누적 거래대금',
  threshold_amount  DECIMAL(24,8) NOT NULL COMMENT '차단 기준 금액 (7일 평균 x 1%)',
  started_at        DATETIME      NOT NULL COMMENT '차단 시작 (KST)',
  ended_at          DATETIME      NOT NULL COMMENT '차단 종료 (시작 + 10분)',
  PRIMARY KEY (block_id),
  UNIQUE KEY uq_blocks_alert (alert_id),
  KEY idx_blocks_user_end (user_id, ended_at),
  CONSTRAINT fk_blocks_user   FOREIGN KEY (user_id)  REFERENCES users (user_id),
  CONSTRAINT fk_blocks_market FOREIGN KEY (market)   REFERENCES markets (market),
  CONSTRAINT fk_blocks_alert  FOREIGN KEY (alert_id) REFERENCES alerts (alert_id)
) COMMENT = '차단 기록';

-- ---------------------------------------------------------------------
-- 9. alert_history : 알림 처리 이력 (대시보드 알림 상세 '처리 이력')
--    알림 발생 자체는 alerts.detected_at으로 표시하고, 여기는 사람이 한 처리만 쌓는다
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS alert_history (
  history_id  BIGINT       NOT NULL AUTO_INCREMENT,
  alert_id    BIGINT       NOT NULL COMMENT '대상 알림',
  action      VARCHAR(50)  NOT NULL COMMENT '확인 시작 / 조치 완료 / 오탐 종결 / 메모 추가 / 차단 수동 해제 등',
  actor       VARCHAR(50)  NOT NULL COMMENT '처리한 사람 이름',
  created_at  DATETIME     NOT NULL COMMENT '처리 시각 (KST)',
  PRIMARY KEY (history_id),
  KEY idx_history_alert (alert_id, created_at),
  CONSTRAINT fk_history_alert FOREIGN KEY (alert_id) REFERENCES alerts (alert_id)
) COMMENT = '알림 처리 이력';

-- ---------------------------------------------------------------------
-- 10. cases : 사건 (같은 종목·같은 날 알림 2건 이상을 하나로 묶음)
--     목록 조회 때 백엔드가 자동으로 만들고, 상태·담당자·메모만 저장한다
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS cases (
  case_id     INT          NOT NULL AUTO_INCREMENT COMMENT '화면 표시: CASE-012',
  market      VARCHAR(20)  NOT NULL COMMENT '종목 코드',
  case_date   DATE         NOT NULL COMMENT '알림 발생 날짜 (KST)',
  status      ENUM('INVESTIGATING','CLOSED') NOT NULL DEFAULT 'INVESTIGATING' COMMENT '조사 중 / 종결',
  staff_id    INT          NULL COMMENT '담당자',
  summary     VARCHAR(500) NULL COMMENT '요약 (비우면 백엔드가 알림으로 자동 작성)',
  memo        VARCHAR(1000) NULL COMMENT '조사 메모',
  created_at  DATETIME     NOT NULL COMMENT '첫 알림 시각 (KST)',
  PRIMARY KEY (case_id),
  UNIQUE KEY uq_cases_market_date (market, case_date),
  CONSTRAINT fk_cases_market FOREIGN KEY (market)   REFERENCES markets (market),
  CONSTRAINT fk_cases_staff  FOREIGN KEY (staff_id) REFERENCES staff (staff_id)
) COMMENT = '사건';

-- ---------------------------------------------------------------------
-- 11. dummy_prices : 종목별 '지금' 더미 가격 (종목당 1줄, 더미 생성기가 1초마다 덮어씀)
--     더미 가격 = 실제 전일 종가 x (1 ± 8~25%). 이상거래 차단 판정용 (시세 카드에는 안 나옴)
--     쓰기: INSERT ... ON DUPLICATE KEY UPDATE
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS dummy_prices (
  market              VARCHAR(20)   NOT NULL COMMENT '종목 코드',
  dummy_price         DECIMAL(20,8) NOT NULL COMMENT '더미 가격',
  prev_closing_price  DECIMAL(20,8) NOT NULL COMMENT '실제 전일 종가 (tickers의 prev_closing_price)',
  change_rate         DECIMAL(10,6) NOT NULL COMMENT '전일 종가 대비 변동률 (-0.215 = -21.5%)',
  level               ENUM('NORMAL','CAUTION','WARNING','DANGER') NOT NULL DEFAULT 'NORMAL' COMMENT '단계 (참고용, 판정 때 서버가 다시 계산)',
  updated_at          DATETIME      NOT NULL COMMENT '마지막 갱신 시각 (KST)',
  PRIMARY KEY (market),
  CONSTRAINT fk_dummy_prices_market FOREIGN KEY (market) REFERENCES markets (market)
) COMMENT = '현재 더미 가격 (차단 판정용)';

-- ---------------------------------------------------------------------
-- 12. dummy_tickers : 더미 가격 1분 이력 (tickers와 같은 모양, 더미 생성기가 1분마다 추가)
--     급등락 알림 판정(detector/price_alerts.py), dummy_prices가 오래됐을 때 차단 판정 보조
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS dummy_tickers (
  id                  BIGINT        NOT NULL AUTO_INCREMENT,
  market              VARCHAR(20)   NOT NULL COMMENT '종목 코드',
  dummy_price         DECIMAL(20,8) NOT NULL COMMENT '더미 가격',
  prev_closing_price  DECIMAL(20,8) NOT NULL COMMENT '실제 전일 종가',
  change_rate         DECIMAL(10,6) NOT NULL COMMENT '전일 종가 대비 변동률',
  level               ENUM('NORMAL','CAUTION','WARNING','DANGER') NOT NULL DEFAULT 'NORMAL' COMMENT '단계',
  collected_at        DATETIME      NOT NULL COMMENT '기록 시각 (KST, 분 단위)',
  PRIMARY KEY (id),
  UNIQUE KEY uq_dummy_tickers_market_time (market, collected_at),
  CONSTRAINT fk_dummy_tickers_market FOREIGN KEY (market) REFERENCES markets (market)
) COMMENT = '더미 가격 1분 이력';

-- ---------------------------------------------------------------------
-- 13. latest_prices : 실시간 현재가 (종목당 1줄, collector loop가 1초마다 덮어씀)
--     대시보드 시세 카드가 이 값을 보여 준다. 여러 Pod(detector)가 같은 값을 보려고
--     파일(prices/latest.json) 대신 DB에 둔다. 10초 넘게 안 바뀌면 tickers(1분)로 대신 보여 준다
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS latest_prices (
  market              VARCHAR(20)   NOT NULL COMMENT '종목 코드',
  trade_price         DECIMAL(20,8) NOT NULL COMMENT '현재가',
  prev_closing_price  DECIMAL(20,8) NOT NULL COMMENT '전일 종가 (KST 0시 기준)',
  signed_change_rate  DECIMAL(10,6) NOT NULL COMMENT '전일 종가 대비 변동률',
  source              VARCHAR(20)   NOT NULL DEFAULT 'bithumb' COMMENT '출처',
  updated_at          DATETIME      NOT NULL COMMENT '마지막 갱신 시각 (KST)',
  PRIMARY KEY (market),
  CONSTRAINT fk_latest_prices_market FOREIGN KEY (market) REFERENCES markets (market)
) COMMENT = '실시간 현재가 (1초)';
