-- 테스트 전용 스키마. 팀원 ERD의 테이블·컬럼 이름을 그대로 옮겼다.
-- 실제 DDL은 팀원이 공유하는 파일을 따른다 (자료형·길이는 다를 수 있음).
DROP DATABASE IF EXISTS coin_watch;
CREATE DATABASE coin_watch DEFAULT CHARACTER SET utf8mb4;
USE coin_watch;

CREATE TABLE markets (
  market       VARCHAR(20) PRIMARY KEY,
  korean_name  VARCHAR(50),
  symbol       CHAR(10)
);

CREATE TABLE users (
  user_id   INT AUTO_INCREMENT PRIMARY KEY,
  user_name VARCHAR(50),
  is_dummy  TINYINT DEFAULT 1
);

CREATE TABLE staff (
  staff_id   INT AUTO_INCREMENT PRIMARY KEY,
  staff_name VARCHAR(50),
  role       VARCHAR(30)
);

CREATE TABLE tickers (
  id                 BIGINT AUTO_INCREMENT PRIMARY KEY,
  market             VARCHAR(20),
  trade_price        DECIMAL(20,8),
  prev_closing_price DECIMAL(20,8),
  signed_change_rate DECIMAL(10,6),
  level              VARCHAR(10),
  collected_at       DATETIME,
  source             VARCHAR(10),
  FOREIGN KEY (market) REFERENCES markets(market)
);

CREATE TABLE daily_candles (
  id                      BIGINT AUTO_INCREMENT PRIMARY KEY,
  market                  VARCHAR(20),
  candle_date_kst         DATE,
  prev_closing_price      DECIMAL(20,8),
  candle_acc_trade_price  DECIMAL(24,8),
  candle_acc_trade_volume DECIMAL(24,8),
  FOREIGN KEY (market) REFERENCES markets(market)
);

CREATE TABLE trades (
  trade_id      BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id       INT,
  market        VARCHAR(20),
  ask_bid       VARCHAR(3),
  trade_amount  DECIMAL(20,2),
  traded_at     DATETIME,
  status        VARCHAR(10),
  reject_reason VARCHAR(100),
  FOREIGN KEY (user_id) REFERENCES users(user_id),
  FOREIGN KEY (market) REFERENCES markets(market)
);

CREATE TABLE alerts (
  alert_id       BIGINT AUTO_INCREMENT PRIMARY KEY,
  market         VARCHAR(20),
  user_id        INT NULL,
  staff_id       INT NULL,
  alert_type     VARCHAR(12),
  level          VARCHAR(10),
  measured_value DECIMAL(10,2),
  status         VARCHAR(15) DEFAULT 'OPEN',
  detected_at    DATETIME,
  due_at         DATETIME NULL,
  closed_at      DATETIME NULL,
  memo           VARCHAR(255) NULL,
  FOREIGN KEY (market) REFERENCES markets(market),
  FOREIGN KEY (user_id) REFERENCES users(user_id),
  FOREIGN KEY (staff_id) REFERENCES staff(staff_id)
);

CREATE TABLE blocks (
  block_id         BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id          INT,
  market           VARCHAR(20),
  alert_id         BIGINT,
  today_amount     DECIMAL(20,2),
  threshold_amount DECIMAL(20,2),
  started_at       DATETIME,
  ended_at         DATETIME,
  FOREIGN KEY (user_id) REFERENCES users(user_id),
  FOREIGN KEY (market) REFERENCES markets(market),
  FOREIGN KEY (alert_id) REFERENCES alerts(alert_id)
);

INSERT INTO markets VALUES
  ('KRW-BTC', '비트코인', 'BTC'),
  ('KRW-ETH', '이더리움', 'ETH'),
  ('KRW-DOGE', '도지코인', 'DOGE');
