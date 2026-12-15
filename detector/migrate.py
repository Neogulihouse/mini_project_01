"""예전에 만든 DB에 더미 가격 저장소를 맞춰 넣는다 (detector 시작 때 1번 실행).

db/schema.sql을 처음부터 적용한 DB는 이미 다 있으므로 아무것도 안 한다.
여러 Pod가 동시에 시작해도 안전하다 (IF NOT EXISTS, 이미 있는 컬럼은 건너뜀).
여기 DDL은 db/schema.sql의 dummy_prices·dummy_tickers·latest_prices·trades 더미 컬럼과 같아야 한다.
"""
import logging

import pymysql

log = logging.getLogger("detector.migrate")

LEVEL_ENUM = "ENUM('NORMAL','CAUTION','WARNING','DANGER')"

TABLES = [
    f"""CREATE TABLE IF NOT EXISTS dummy_prices (
      market              VARCHAR(20)   NOT NULL COMMENT '종목 코드',
      dummy_price         DECIMAL(20,8) NOT NULL COMMENT '더미 가격',
      prev_closing_price  DECIMAL(20,8) NOT NULL COMMENT '실제 전일 종가 (tickers의 prev_closing_price)',
      change_rate         DECIMAL(10,6) NOT NULL COMMENT '전일 종가 대비 변동률 (-0.215 = -21.5%)',
      level               {LEVEL_ENUM} NOT NULL DEFAULT 'NORMAL' COMMENT '단계 (참고용, 판정 때 서버가 다시 계산)',
      updated_at          DATETIME      NOT NULL COMMENT '마지막 갱신 시각 (KST)',
      PRIMARY KEY (market),
      CONSTRAINT fk_dummy_prices_market FOREIGN KEY (market) REFERENCES markets (market)
    ) COMMENT = '현재 더미 가격 (차단 판정용)'""",
    f"""CREATE TABLE IF NOT EXISTS dummy_tickers (
      id                  BIGINT        NOT NULL AUTO_INCREMENT,
      market              VARCHAR(20)   NOT NULL COMMENT '종목 코드',
      dummy_price         DECIMAL(20,8) NOT NULL COMMENT '더미 가격',
      prev_closing_price  DECIMAL(20,8) NOT NULL COMMENT '실제 전일 종가',
      change_rate         DECIMAL(10,6) NOT NULL COMMENT '전일 종가 대비 변동률',
      level               {LEVEL_ENUM} NOT NULL DEFAULT 'NORMAL' COMMENT '단계',
      collected_at        DATETIME      NOT NULL COMMENT '기록 시각 (KST, 분 단위)',
      PRIMARY KEY (id),
      UNIQUE KEY uq_dummy_tickers_market_time (market, collected_at),
      CONSTRAINT fk_dummy_tickers_market FOREIGN KEY (market) REFERENCES markets (market)
    ) COMMENT = '더미 가격 1분 이력'""",
    """CREATE TABLE IF NOT EXISTS latest_prices (
  market              VARCHAR(20)   NOT NULL COMMENT '종목 코드',
  trade_price         DECIMAL(20,8) NOT NULL COMMENT '현재가',
  prev_closing_price  DECIMAL(20,8) NOT NULL COMMENT '전일 종가 (KST 0시 기준)',
  signed_change_rate  DECIMAL(10,6) NOT NULL COMMENT '전일 종가 대비 변동률',
  source              VARCHAR(20)   NOT NULL DEFAULT 'bithumb' COMMENT '출처',
  updated_at          DATETIME      NOT NULL COMMENT '마지막 갱신 시각 (KST)',
  PRIMARY KEY (market),
  CONSTRAINT fk_latest_prices_market FOREIGN KEY (market) REFERENCES markets (market)
) COMMENT = '실시간 현재가 (1초)'""",
]

TRADE_COLUMNS = [
    ("dummy_price", "DECIMAL(20,8) NULL COMMENT '판정에 쓴 더미 가격 (없으면 NULL)'"),
    ("dummy_change_rate", "DECIMAL(10,6) NULL COMMENT '판정에 쓴 더미 가격의 전일 종가 대비 변동률'"),
    ("dummy_level", f"{LEVEL_ENUM} NULL COMMENT '판정에 쓴 종목 단계'"),
]


def ensure_dummy_schema(conn):
    """없는 더미 테이블·컬럼만 추가한다. 반환: 추가한 것 목록."""
    added = []
    with conn.cursor() as cur:
        cur.execute("SELECT table_name AS t FROM information_schema.tables WHERE table_schema = DATABASE()")
        tables = {(r["t"] if isinstance(r, dict) else r[0]).lower() for r in cur.fetchall()}
        for ddl in TABLES:
            name = ddl.split("EXISTS", 1)[1].split("(", 1)[0].strip()
            if name not in tables:
                cur.execute(ddl)
                added.append(name)
        cur.execute("SELECT column_name AS c FROM information_schema.columns "
                    "WHERE table_schema = DATABASE() AND table_name = 'trades'")
        cols = {(r["c"] if isinstance(r, dict) else r[0]).lower() for r in cur.fetchall()}
        for name, definition in TRADE_COLUMNS:
            if name in cols:
                continue
            try:
                cur.execute(f"ALTER TABLE trades ADD COLUMN {name} {definition}")
                added.append(f"trades.{name}")
            except pymysql.err.OperationalError as e:
                if e.args[0] != 1060:  # 1060 = 다른 Pod가 먼저 추가함
                    raise
    conn.commit()
    return added


def close_block_alerts(conn):
    """예전 버전이 '미처리'로 남긴 BLOCK 알림 중 실제로 차단된 것(blocks 행이 있음)을 '조치 완료'로 닫는다.

    차단은 서버가 바로 조치하므로 지금은 BLOCK 알림을 처음부터 RESOLVED로 만든다 (blocking.process_trade).
    반환: 닫은 알림 수
    """
    from blocking import SYSTEM_ACTOR
    with conn.cursor() as cur:
        cur.execute("""SELECT a.alert_id AS id, b.started_at AS at FROM alerts a
                       JOIN blocks b ON b.alert_id = a.alert_id
                       WHERE a.alert_type = 'BLOCK' AND a.status IN ('OPEN', 'CHECKING')""")
        rows = [(r["id"], r["at"]) if isinstance(r, dict) else (r[0], r[1]) for r in cur.fetchall()]
        if not rows:
            return 0
        cur.execute("SELECT staff_id FROM staff WHERE staff_name = %s LIMIT 1", (SYSTEM_ACTOR,))
        row = cur.fetchone()
        if row:
            staff_id = row["staff_id"] if isinstance(row, dict) else row[0]
        else:
            cur.execute("INSERT INTO staff (staff_name) VALUES (%s)", (SYSTEM_ACTOR,))
            staff_id = cur.lastrowid
        for alert_id, at in rows:
            cur.execute("""UPDATE alerts SET status = 'RESOLVED', closed_at = %s,
                                  staff_id = COALESCE(staff_id, %s)
                           WHERE alert_id = %s AND status IN ('OPEN', 'CHECKING')""", (at, staff_id, alert_id))
            cur.execute("INSERT INTO alert_history (alert_id, action, actor, created_at) "
                        "VALUES (%s, '자동 차단 (조치 완료)', %s, %s)", (alert_id, SYSTEM_ACTOR, at))
    conn.commit()
    return len(rows)
