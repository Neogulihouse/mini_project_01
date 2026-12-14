"""실시간 현재가 저장소: DB latest_prices 테이블 (종목당 1줄).

collector loop가 1초마다 빗썸 현재가를 덮어쓰고, detector의 /api/markets가 읽어 대시보드 시세 카드에 보여 준다.
예전에는 prices/latest.json 파일이었지만, 쿠버네티스에서는 Pod마다 디스크가 달라
collector가 쓴 파일을 detector Pod가 볼 수 없어서 모든 Pod가 같이 보는 DB로 옮겼다.

1초마다 새로 접속하지 않도록 연결 1개를 계속 쓰고, 끊기면 다음 호출에서 다시 접속한다.
"""
import logging
from datetime import datetime, timedelta, timezone

import db

KST = timezone(timedelta(hours=9))
log = logging.getLogger("collector.prices")

UPSERT = """INSERT INTO latest_prices (market, trade_price, prev_closing_price, signed_change_rate, source, updated_at)
VALUES (%s, %s, %s, %s, %s, %s)
ON DUPLICATE KEY UPDATE trade_price = VALUES(trade_price), prev_closing_price = VALUES(prev_closing_price),
  signed_change_rate = VALUES(signed_change_rate), source = VALUES(source), updated_at = VALUES(updated_at)"""

_conn = None


def _connection():
    global _conn
    if _conn is None:
        _conn = db.get_connection()
    return _conn


def write_latest(tickers, source):
    """현재가 목록을 latest_prices에 덮어쓴다.

    tickers: [{market, trade_price, prev_closing_price, signed_change_rate}, ...]
    반환: 성공 여부 (DB가 잠깐 끊겨도 예외를 내지 않고 False → 다음 초에 다시 시도)
    """
    global _conn
    now = datetime.now(KST).replace(microsecond=0, tzinfo=None)
    rows = [(t["market"], t["trade_price"], t["prev_closing_price"], t["signed_change_rate"], source, now)
            for t in tickers]
    try:
        conn = _connection()
        with conn.cursor() as cur:
            cur.executemany(UPSERT, rows)
        conn.commit()
        return True
    except Exception as e:  # noqa: BLE001
        log.debug("latest_prices 쓰기 실패: %r", e)
        try:
            if _conn is not None:
                _conn.close()
        except Exception:  # noqa: BLE001
            pass
        _conn = None
        return False
