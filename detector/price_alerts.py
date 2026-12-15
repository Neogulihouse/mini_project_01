"""급등락 알림(주의·경고·위험)을 더미 가격 1분 이력(dummy_tickers)으로 만든다.

대시보드 시세 카드·종목 시세는 실제 빗썸 시세(latest_prices·tickers) 그대로이고,
알림만 더미 가격 기준이다. 규칙은 collector(실제 시세 판정)와 같다.
  - 단계: 전일 종가 대비 변화율 ±8% 주의 / ±15% 경고 / ±20% 위험 (blocking.level_of)
  - 지속 조건: 직전 1분 이력(2분 이내)이 같은 단계·같은 방향일 때만
  - 중복 방지: 같은 날·같은 종목·같은 유형·같은 단계 알림은 1번만
더미 생성기가 POST /api/dummy/prices에 minute=true로 보낼 때(1분에 1번) 호출된다.

알림의 detected_at은 그 1분 이력의 collected_at과 같게 넣는다.
→ 알림 상세의 가격(dummy_tickers 조인)과 더미 초기화(/api/dummy/reset) 때 이 값으로 더미 알림을 찾는다.
"""
import logging
import os
from datetime import timedelta

log = logging.getLogger("detector.price_alerts")

SUSTAIN_WINDOW = timedelta(minutes=2)  # 직전 이력이 이보다 오래됐으면 지속으로 보지 않는다
SLA = timedelta(minutes=int(os.environ.get("SLA_MINUTES", "30")))  # 알림 처리 기한 (due_at)


def insert_alert_once_per_day(cur, market, alert_type, level, measured_value, detected_at):
    """같은 날 같은 종목·유형·단계 알림이 이미 있으면 만들지 않는다 (collector와 같은 규칙)."""
    day_start = detected_at.replace(hour=0, minute=0, second=0, microsecond=0)
    cur.execute(
        """SELECT alert_id FROM alerts
           WHERE market = %s AND alert_type = %s AND level = %s
             AND detected_at >= %s AND detected_at < %s
           LIMIT 1""",
        (market, alert_type, level, day_start, day_start + timedelta(days=1)),
    )
    if cur.fetchone():
        return None
    cur.execute(
        """INSERT INTO alerts (market, alert_type, level, measured_value, status, detected_at, due_at)
           VALUES (%s, %s, %s, %s, 'OPEN', %s, %s)""",
        (market, alert_type, level, round(measured_value, 2), detected_at, detected_at + SLA),
    )
    log.info("더미 가격 알림 생성: %s %s %s %.2f%%", market, alert_type, level, measured_value)
    return cur.lastrowid


def check_minute(cur, rows, at):
    """방금 저장한 1분 이력으로 급등락을 판정한다.

    rows: [(market, dummy_price, prev_closing_price, change_rate, level)], at: 그 1분 이력의 collected_at.
    반환: 새로 만든 알림 id 목록.
    """
    created = []
    for market, _price, _prev, rate, level in rows:
        if level == "NORMAL":
            continue
        cur.execute(
            """SELECT level, change_rate, collected_at FROM dummy_tickers
               WHERE market = %s AND collected_at < %s
               ORDER BY collected_at DESC LIMIT 1""",
            (market, at),
        )
        prev = cur.fetchone()
        if not prev or at - prev["collected_at"] > SUSTAIN_WINDOW:
            continue
        if prev["level"] != level or (float(prev["change_rate"]) > 0) != (float(rate) > 0):
            continue
        alert_type = "PRICE_UP" if float(rate) > 0 else "PRICE_DOWN"
        aid = insert_alert_once_per_day(cur, market, alert_type, level, float(rate) * 100, at)
        if aid:
            created.append(aid)
    return created
