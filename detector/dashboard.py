"""대시보드(dashboard/) 화면이 부르는 API.

프런트(dashboard/js)가 기준이다. 주소·필드 이름·값 형식은 dashboard/js/api.js, views/*.js,
mock.js, mock-extra.js가 기대하는 모양 그대로 맞춘다.

값 변환 규칙
  - 코드값은 소문자: alert_type PRICE_UP → type "price_up", level CAUTION → stage "caution"
  - 알림 상태: OPEN → open, CHECKING → checking, RESOLVED → done, FALSE_POSITIVE → false_positive
  - 시각: "2026-12-05T21:07:00+09:00" (KST, 시간대 표시 포함)
  - 알림 번호: "ALT-0042", 사건 번호: "CASE-012"
"""
import os
import socket
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

import blocking
import k8s_status
from db import get_db

KST = timezone(timedelta(hours=9))
MARKETS = os.environ.get("MARKETS", "KRW-BTC,KRW-ETH,KRW-DOGE").split(",")
SLA_TARGET = float(os.environ.get("SLA_TARGET", "95"))  # SLA 준수율 목표 (%)
SLA_MINUTES = int(os.environ.get("SLA_MINUTES", "30"))  # 알림 처리 기한 (분)
# 로그인이 없으므로 처리한 사람을 따로 받지 않으면 이 이름으로 기록한다 (dashboard 코드의 ME와 같음)
DEFAULT_ASSIGNEE = os.environ.get("DEFAULT_ASSIGNEE", "진성현")
POD_NAME = os.environ.get("HOSTNAME") or socket.gethostname()
STARTED_AT = time.time()
# 가격 저장소: 대시보드 현재가는 이 파일에 적힌 값을 그대로 보여 준다 (collector가 1초마다 씀)
# 파일이 이보다 오래됐으면(수집기가 꺼짐, 재생·서버만 실행 등) DB의 마지막 1분 시세를 보여 준다
PRICES_MAX_AGE_SEC = float(os.environ.get("PRICES_MAX_AGE_SEC", "10"))
META_CACHE_SEC = 60  # 종목 이름·7일 평균 일 거래대금은 1분 동안 재사용 (화면이 1초마다 불러서)
PRICE_LEVELS = [(0.20, "danger"), (0.15, "warning"), (0.08, "caution")]  # collector/rules.py와 같은 기준

STATUS_OUT = {"OPEN": "open", "CHECKING": "checking", "RESOLVED": "done", "FALSE_POSITIVE": "false_positive"}
STATUS_IN = {v: k for k, v in STATUS_OUT.items()}
CASE_STATUS_OUT = {"INVESTIGATING": "investigating", "CLOSED": "closed"}
CASE_STATUS_IN = {v: k for k, v in CASE_STATUS_OUT.items()}
STAGE_RANK = {"info": 1, "caution": 2, "warning": 3, "danger": 4}
STAGE_LABEL = {"info": "정보", "caution": "주의", "warning": "경고", "danger": "위험"}
TYPE_LABEL = {"price_up": "시세 급등", "price_down": "시세 급락", "volume": "거래량 급증", "block": "대량 거래 차단"}
CASE_TEXT = {"price_up": "시세 급변(상승)", "price_down": "시세 급변(하락)",
             "volume": "거래량 급증", "block": "대량 거래 차단 발동"}
HISTORY_ACTION = {"checking": "확인 시작", "done": "조치 완료", "false_positive": "오탐 종결", "open": "미처리로 변경"}

router = APIRouter(prefix="/api")


# ─────────────────────────────
# 공통 변환
# ─────────────────────────────
def now_kst():
    return datetime.now(KST).replace(microsecond=0, tzinfo=None)


def day_start(at):
    return at.replace(hour=0, minute=0, second=0, microsecond=0)


def iso(dt):
    """DB의 KST DATETIME → "2026-12-05T21:07:00+09:00"."""
    return dt.strftime("%Y-%m-%dT%H:%M:%S+09:00") if dt else None


def f(v):
    return float(v) if v is not None else None


def alert_code(alert_id):
    return f"ALT-{alert_id:04d}"


def case_code(case_id):
    return f"CASE-{case_id:03d}"


def parse_code(code, prefix):
    """"ALT-0042" / "0042" / "42" → 42."""
    s = code.upper()
    if s.startswith(prefix + "-"):
        s = s[len(prefix) + 1:]
    if not s.isdigit():
        raise HTTPException(404, f"{code} 형식이 올바르지 않습니다")
    return int(s)


def value_text(alert_type, measured_value):
    """알림 '값' 칸: 급등락·거래량은 부호 포함 "+21.40%", 차단은 "1.42%"."""
    v = float(measured_value)
    return f"{v:.2f}%" if alert_type == "BLOCK" else f"{v:+.2f}%"


def rule_text(type_, stage, value, user_name=None):
    """판정 근거 문장 (dashboard mock-extra.js의 ruleText와 같은 문장)."""
    if type_ in ("price_up", "price_down"):
        rng = {"caution": "±8%", "warning": "±15%", "danger": "±20%"}.get(stage, "")
        return f"전일 종가 대비 {value} → {rng} 초과 → {STAGE_LABEL.get(stage, stage)}"
    if type_ == "volume":
        return f"거래량 7일 평균 대비 {value} → +20% 초과 → 정보"
    who = f"{user_name}: " if user_name else ""
    return f"{who}더미 가격이 위험 단계(±20%)인 종목에서 당일 누적 거래대금이 7일 평균 일거래대금의 {value} → 1% 이상 → 10분 차단"


def pct_change(cur_value, prev_value):
    """이전 기간 대비 증감률 (%, 정수). 이전이 0이면 지금이 있으면 100, 없으면 0."""
    if not prev_value:
        return 100 if cur_value else 0
    return round((cur_value - prev_value) / prev_value * 100)


def get_or_create_staff(cur, name):
    cur.execute("SELECT staff_id FROM staff WHERE staff_name = %s LIMIT 1", (name,))
    row = cur.fetchone()
    if row:
        return row["staff_id"]
    cur.execute("INSERT INTO staff (staff_name) VALUES (%s)", (name,))
    return cur.lastrowid


# ─────────────────────────────
# 알림 (목록·상세·상태 변경)
# ─────────────────────────────
ALERT_SELECT = """
SELECT a.alert_id, a.market, a.alert_type, a.level, a.measured_value, a.status, a.detected_at,
       a.memo, a.user_id, u.user_name, s.staff_name,
       COALESCE(dt.dummy_price, (SELECT t.trade_price FROM tickers t
         WHERE t.market = a.market AND t.collected_at <= a.detected_at
         ORDER BY t.collected_at DESC LIMIT 1)) AS price,
       COALESCE(dt.prev_closing_price, (SELECT t.prev_closing_price FROM tickers t
         WHERE t.market = a.market AND t.collected_at <= a.detected_at
         ORDER BY t.collected_at DESC LIMIT 1)) AS prev_close
FROM alerts a
LEFT JOIN users u ON u.user_id = a.user_id
LEFT JOIN staff s ON s.staff_id = a.staff_id
-- 더미 가격 급등락 알림은 그 1분 이력의 더미 가격을 보여 준다 (detector/price_alerts.py)
LEFT JOIN dummy_tickers dt ON dt.market = a.market AND dt.collected_at = a.detected_at
                          AND a.alert_type IN ('PRICE_UP', 'PRICE_DOWN')
"""


def load_alerts(cur, where="", params=(), limit=100, offset=0):
    """알림을 대시보드 모양으로 만든다 (detail·history 포함), 최신순."""
    cur.execute(f"{ALERT_SELECT} {where} ORDER BY a.detected_at DESC, a.alert_id DESC LIMIT %s OFFSET %s",
                (*params, limit, offset))
    rows = cur.fetchall()
    if not rows:
        return []
    ids = [r["alert_id"] for r in rows]
    cur.execute(
        f"SELECT alert_id, action, actor, created_at FROM alert_history "
        f"WHERE alert_id IN ({','.join(['%s'] * len(ids))}) ORDER BY created_at, history_id",
        ids,
    )
    history = {}
    for h in cur.fetchall():
        history.setdefault(h["alert_id"], []).append(
            {"at": iso(h["created_at"]), "action": h["action"], "by": h["actor"]})

    out = []
    for r in rows:
        type_, stage = r["alert_type"].lower(), r["level"].lower()
        value = value_text(r["alert_type"], r["measured_value"])
        out.append({
            "alert_id": alert_code(r["alert_id"]),
            "market": r["market"],
            "type": type_,
            "stage": stage,
            "value": value,
            "measured_value": f(r["measured_value"]),
            "status": STATUS_OUT[r["status"]],
            "created_at": iso(r["detected_at"]),
            "detail": {
                "prev_close": f(r["prev_close"]) or 0,
                "price": f(r["price"]) or 0,
                "rule": rule_text(type_, stage, value, r["user_name"]),
            },
            "assignee": r["staff_name"],
            "user": r["user_name"],
            "memo": r["memo"] or "",
            "history": [{"at": iso(r["detected_at"]), "action": "알림 발생 (자동 감지)", "by": "detector"}]
                       + history.get(r["alert_id"], []),
        })
    return out


@router.get("/alerts")
def list_alerts(limit: int = Query(100, ge=1, le=1000), offset: int = Query(0, ge=0),
                market: Optional[str] = None,
                type: Optional[Literal["price_up", "price_down", "volume", "block"]] = None,
                stage: Optional[Literal["info", "caution", "warning", "danger"]] = None,
                status: Optional[Literal["open", "checking", "done", "false_positive"]] = None,
                conn=Depends(get_db)):
    """알림 목록 (배열, 최신순). 화면은 limit=10(대시보드), 100(알림·사건 화면)으로 부른다."""
    where, params = [], []
    if market:
        where.append("a.market = %s"); params.append(market)
    if type:
        where.append("a.alert_type = %s"); params.append(type.upper())
    if stage:
        where.append("a.level = %s"); params.append(stage.upper())
    if status:
        where.append("a.status = %s"); params.append(STATUS_IN[status])
    with conn.cursor() as cur:
        return load_alerts(cur, ("WHERE " + " AND ".join(where)) if where else "", params, limit, offset)


@router.get("/alerts/daily")
def alerts_daily(days: int = Query(7, ge=1, le=90), conn=Depends(get_db)):
    """일별 알림 수 [{date, count}] (날짜 오름차순, 알림 없는 날은 0)."""
    today = day_start(now_kst())
    since = today - timedelta(days=days - 1)
    with conn.cursor() as cur:
        cur.execute("""SELECT DATE(detected_at) AS d, COUNT(*) AS n FROM alerts
                       WHERE detected_at >= %s GROUP BY d""", (since,))
        counts = {r["d"]: r["n"] for r in cur.fetchall()}
    return [{"date": (since + timedelta(days=i)).date().isoformat(),
             "count": counts.get((since + timedelta(days=i)).date(), 0)} for i in range(days)]


@router.get("/alerts/stages")
def alerts_stages(days: int = Query(7, ge=1, le=90), conn=Depends(get_db)):
    """단계별 알림 분포 {caution, warning, danger, volume} (최근 N일, 오늘 포함).

    알림 목록·통계(/api/stats daily)와 같은 기준: 거래량 급증은 volume,
    나머지(급등락·차단)는 알림의 단계(level)대로 센다. 차단 알림은 BLOCK_ALERT_LEVEL(현재 danger)에 들어간다.
    """
    since = day_start(now_kst()) - timedelta(days=days - 1)
    with conn.cursor() as cur:
        cur.execute("""SELECT alert_type, level, COUNT(*) AS n FROM alerts
                       WHERE detected_at >= %s GROUP BY alert_type, level""", (since,))
        rows = cur.fetchall()
    out = {"caution": 0, "warning": 0, "danger": 0, "volume": 0}
    for r in rows:
        key = "volume" if r["alert_type"] == "VOLUME" else r["level"].lower()
        if key in out:
            out[key] += r["n"]
    return out


class AlertPatch(BaseModel):
    status: Optional[Literal["open", "checking", "done", "false_positive"]] = None
    memo: Optional[str] = None
    assignee: Optional[str] = None  # 비우면 DEFAULT_ASSIGNEE


@router.patch("/alerts/{alert_id}")
def patch_alert(alert_id: str, body: AlertPatch, conn=Depends(get_db)):
    """알림 상태·메모 변경. 바뀐 내용은 처리 이력(alert_history)에 남는다."""
    aid = parse_code(alert_id, "ALT")
    now = now_kst()
    actor = (body.assignee or DEFAULT_ASSIGNEE).strip()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT alert_id, status, memo, staff_id FROM alerts WHERE alert_id = %s FOR UPDATE",
                        (aid,))
            a = cur.fetchone()
            if not a:
                raise HTTPException(404, f"{alert_id} 없음")
            if body.status and STATUS_IN[body.status] != a["status"]:
                new_status = STATUS_IN[body.status]
                closed_at = now if new_status in ("RESOLVED", "FALSE_POSITIVE") else None
                staff_id = a["staff_id"]
                if staff_id is None and new_status != "OPEN":
                    staff_id = get_or_create_staff(cur, actor)
                cur.execute("UPDATE alerts SET status = %s, closed_at = %s, staff_id = %s WHERE alert_id = %s",
                            (new_status, closed_at, staff_id, aid))
                cur.execute("INSERT INTO alert_history (alert_id, action, actor, created_at) VALUES (%s, %s, %s, %s)",
                            (aid, HISTORY_ACTION[body.status], actor, now))
            if body.memo is not None and body.memo.strip() != (a["memo"] or ""):
                memo = body.memo.strip()
                cur.execute("UPDATE alerts SET memo = %s WHERE alert_id = %s", (memo or None, aid))
                if memo:
                    cur.execute("INSERT INTO alert_history (alert_id, action, actor, created_at) "
                                "VALUES (%s, '메모 추가', %s, %s)", (aid, actor, now))
            result = load_alerts(cur, "WHERE a.alert_id = %s", (aid,), 1)[0]
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return result


# ─────────────────────────────
# 상단 요약 카드
# ─────────────────────────────
def period_stats(cur, start, end, now):
    """기간 [start, end) 알림 지표: 개수, 오탐률, 평균 처리 시간, SLA 준수율.

    오탐률 = 오탐 종결 ÷ (조치 완료 + 오탐 종결)
    평균 처리 시간 = 종결된 알림의 (종결 시각 - 발생 시각) 평균
    SLA 준수율 = 기한 안에 종결된 알림 ÷ (종결됐거나 기한이 지난 알림). 기한이 없는 옛 알림은 발생 + SLA_MINUTES
    """
    cur.execute(
        f"""SELECT COUNT(*) AS total,
                  SUM(status = 'FALSE_POSITIVE') AS fp,
                  SUM(status IN ('RESOLVED', 'FALSE_POSITIVE')) AS closed,
                  AVG(CASE WHEN closed_at IS NOT NULL
                           THEN TIMESTAMPDIFF(SECOND, detected_at, closed_at) END) AS handle_sec,
                  SUM(closed_at IS NOT NULL
                      AND closed_at <= COALESCE(due_at, detected_at + INTERVAL {SLA_MINUTES} MINUTE)) AS sla_met,
                  SUM(closed_at IS NOT NULL
                      OR COALESCE(due_at, detected_at + INTERVAL {SLA_MINUTES} MINUTE) <= %s) AS sla_due
           FROM alerts WHERE detected_at >= %s AND detected_at < %s""",
        (now, start, end),
    )
    r = cur.fetchone()
    total, fp, closed = int(r["total"] or 0), int(r["fp"] or 0), int(r["closed"] or 0)
    sla_due, sla_met = int(r["sla_due"] or 0), int(r["sla_met"] or 0)
    return {
        "total": total,
        "fp_rate": round(fp / closed * 100, 1) if closed else 0.0,
        "avg_handle_min": round(float(r["handle_sec"]) / 60, 1) if r["handle_sec"] is not None else 0.0,
        "sla_rate": round(sla_met / sla_due * 100, 1) if sla_due else 100.0,
    }


def blocked_users(cur, start, end):
    cur.execute("SELECT COUNT(DISTINCT user_id) AS n FROM blocks WHERE started_at >= %s AND started_at < %s",
                (start, end))
    return cur.fetchone()["n"]


@router.get("/summary")
def summary(conn=Depends(get_db)):
    """대시보드 상단 카드 4개 (이번 주 = 오늘 포함 최근 7일, 지난주 = 그 전 7일)."""
    now = now_kst()
    week_start = day_start(now) - timedelta(days=6)
    prev_start = week_start - timedelta(days=7)
    end = now + timedelta(seconds=1)
    with conn.cursor() as cur:
        cur_w = period_stats(cur, week_start, end, now)
        prev_w = period_stats(cur, prev_start, week_start, now)
        bu, bu_prev = blocked_users(cur, week_start, end), blocked_users(cur, prev_start, week_start)
        cur.execute("SELECT COUNT(DISTINCT user_id) AS n FROM blocks WHERE started_at <= %s AND ended_at > %s",
                    (now, now))
        blocked_now = cur.fetchone()["n"]
        cur.execute("SELECT COUNT(*) AS n FROM alerts WHERE detected_at >= %s", (day_start(now),))
        today = cur.fetchone()["n"]
    return {
        "week_alerts": cur_w["total"],
        "week_alerts_delta_pct": pct_change(cur_w["total"], prev_w["total"]),
        "blocked_users": bu,
        "blocked_users_delta": bu - bu_prev,
        "false_positive_rate": cur_w["fp_rate"],
        "false_positive_delta_pp": round(cur_w["fp_rate"] - prev_w["fp_rate"], 1),
        "sla_rate": cur_w["sla_rate"],
        "sla_target": SLA_TARGET,
        # 화면에서 아직 안 쓰는 참고값
        "alerts_today": today,
        "blocked_users_now": blocked_now,
        "as_of": iso(now),
    }


# ─────────────────────────────
# 통계 화면
# ─────────────────────────────
@router.get("/stats")
def stats(days: int = Query(7, ge=1, le=90), conn=Depends(get_db)):
    """통계 화면: KPI 4개(이전 같은 길이 기간 대비), 일별 단계 누적, 유형별, 종목별, 일별 오탐률."""
    now = now_kst()
    start = day_start(now) - timedelta(days=days - 1)
    prev_start = start - timedelta(days=days)
    end = now + timedelta(seconds=1)
    with conn.cursor() as cur:
        c, p = period_stats(cur, start, end, now), period_stats(cur, prev_start, start, now)
        cur.execute("""SELECT DATE(detected_at) AS d, alert_type, level, status, COUNT(*) AS n
                       FROM alerts WHERE detected_at >= %s GROUP BY d, alert_type, level, status""", (start,))
        rows = cur.fetchall()
        cur.execute("SELECT market, COUNT(*) AS n FROM alerts WHERE detected_at >= %s GROUP BY market", (start,))
        by_market_rows = {r["market"]: r["n"] for r in cur.fetchall()}

    dates = [(start + timedelta(days=i)).date() for i in range(days)]
    daily = {d: {"date": d.isoformat(), "caution": 0, "warning": 0, "danger": 0, "volume": 0} for d in dates}
    fp = {d: [0, 0] for d in dates}  # [오탐, 종결]
    by_type = {"price_up": 0, "price_down": 0, "volume": 0, "block": 0}
    for r in rows:
        if r["d"] not in daily:
            continue
        by_type[r["alert_type"].lower()] += r["n"]
        # 단계 누적: 거래량 급증은 volume, 나머지(급등락·차단)는 단계별
        key = "volume" if r["alert_type"] == "VOLUME" else r["level"].lower()
        if key in daily[r["d"]]:
            daily[r["d"]][key] += r["n"]
        if r["status"] in ("RESOLVED", "FALSE_POSITIVE"):
            fp[r["d"]][1] += r["n"]
            if r["status"] == "FALSE_POSITIVE":
                fp[r["d"]][0] += r["n"]
    return {
        "kpi": {
            "total_alerts": c["total"], "total_delta_pct": pct_change(c["total"], p["total"]),
            "fp_rate": c["fp_rate"], "fp_delta_pp": round(c["fp_rate"] - p["fp_rate"], 1),
            "avg_handle_min": c["avg_handle_min"],
            "avg_handle_delta_min": round(c["avg_handle_min"] - p["avg_handle_min"], 1),
            "sla_rate": c["sla_rate"], "sla_target": SLA_TARGET,
        },
        "daily": [daily[d] for d in dates],
        "by_type": by_type,
        "by_market": {m: by_market_rows.get(m, 0) for m in MARKETS},
        "fp_trend": [{"date": d.isoformat(), "rate": round(fp[d][0] / fp[d][1] * 100, 1) if fp[d][1] else 0}
                     for d in dates],
    }


# ─────────────────────────────
# 사건 (같은 종목·같은 날 알림 2건 이상)
# ─────────────────────────────
def sync_cases(cur):
    """알림 묶음 중 아직 사건이 없는 것을 사건으로 만든다."""
    cur.execute("""INSERT IGNORE INTO cases (market, case_date, created_at)
                   SELECT market, DATE(detected_at), MIN(detected_at) FROM alerts
                   GROUP BY market, DATE(detected_at) HAVING COUNT(*) >= 2""")
    # 사건이 생긴 뒤 더 이른 알림이 들어온 경우(과거 데이터 재생) 생성 시각을 맞춘다
    cur.execute("""UPDATE cases c JOIN (
                     SELECT market, DATE(detected_at) AS d, MIN(detected_at) AS first FROM alerts
                     GROUP BY market, DATE(detected_at)) x
                   ON x.market = c.market AND x.d = c.case_date
                   SET c.created_at = x.first WHERE c.created_at <> x.first""")


def load_cases(cur, case_id=None):
    sql = """SELECT c.case_id, c.market, c.case_date, c.status, c.summary, c.memo, c.created_at,
                    m.korean_name, s.staff_name
             FROM cases c JOIN markets m ON m.market = c.market
             LEFT JOIN staff s ON s.staff_id = c.staff_id"""
    params = ()
    if case_id is not None:
        sql += " WHERE c.case_id = %s"
        params = (case_id,)
    cur.execute(sql + " ORDER BY c.created_at DESC", params)
    cases = cur.fetchall()
    if not cases:
        return []

    keys = {(c["market"], c["case_date"]) for c in cases}
    dates = sorted({k[1] for k in keys})
    cur.execute(
        f"""SELECT alert_id, market, alert_type, level, measured_value, detected_at, DATE(detected_at) AS d
            FROM alerts WHERE DATE(detected_at) IN ({','.join(['%s'] * len(dates))})
            ORDER BY detected_at, alert_id""",
        dates,
    )
    alerts = {}
    for a in cur.fetchall():
        if (a["market"], a["d"]) in keys:
            alerts.setdefault((a["market"], a["d"]), []).append(a)

    out = []
    for c in cases:
        group = alerts.get((c["market"], c["case_date"]), [])
        top = "info"
        type_counts = {}
        timeline = []
        for a in group:
            type_, stage = a["alert_type"].lower(), a["level"].lower()
            if STAGE_RANK.get(stage, 0) > STAGE_RANK[top]:
                top = stage
            type_counts[type_] = type_counts.get(type_, 0) + 1
            timeline.append({"at": iso(a["detected_at"]),
                             "text": f"{CASE_TEXT[type_]} · {value_text(a['alert_type'], a['measured_value'])}",
                             "kind": type_, "alert_id": alert_code(a["alert_id"])})
        auto_summary = (f"{c['korean_name']} {c['case_date']:%m/%d} 알림 {len(group)}건 (최고 {STAGE_LABEL[top]}): "
                        + ", ".join(f"{TYPE_LABEL[t]} {n}건" for t, n in type_counts.items()))
        out.append({
            "case_id": case_code(c["case_id"]),
            "market": c["market"],
            "top_stage": top,
            "alert_ids": [t["alert_id"] for t in timeline],
            "status": CASE_STATUS_OUT[c["status"]],
            "assignee": c["staff_name"] or "미지정",
            "created_at": iso(c["created_at"]),
            "summary": c["summary"] or auto_summary,
            "memo": c["memo"] or "",
            "timeline": timeline,
        })
    return out


@router.get("/cases")
def list_cases(conn=Depends(get_db)):
    """사건 목록 (최신순). 부를 때마다 새 알림 묶음을 사건으로 만든다."""
    with conn.cursor() as cur:
        sync_cases(cur)
        conn.commit()
        return load_cases(cur)


@router.get("/cases/{case_id}")
def get_case(case_id: str, conn=Depends(get_db)):
    with conn.cursor() as cur:
        rows = load_cases(cur, parse_code(case_id, "CASE"))
    if not rows:
        raise HTTPException(404, f"{case_id} 없음")
    return rows[0]


class CasePatch(BaseModel):
    status: Optional[Literal["investigating", "closed"]] = None
    memo: Optional[str] = None
    summary: Optional[str] = None
    assignee: Optional[str] = None


@router.patch("/cases/{case_id}")
def patch_case(case_id: str, body: CasePatch, conn=Depends(get_db)):
    """사건 상태(조사 중/종결)·메모·요약·담당자 변경."""
    cid = parse_code(case_id, "CASE")
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT case_id, staff_id FROM cases WHERE case_id = %s FOR UPDATE", (cid,))
            c = cur.fetchone()
            if not c:
                raise HTTPException(404, f"{case_id} 없음")
            sets, params = [], []
            if body.status:
                sets.append("status = %s"); params.append(CASE_STATUS_IN[body.status])
            if body.memo is not None:
                sets.append("memo = %s"); params.append(body.memo.strip() or None)
            if body.summary is not None:
                sets.append("summary = %s"); params.append(body.summary.strip() or None)
            if body.assignee or c["staff_id"] is None:
                sets.append("staff_id = %s"); params.append(get_or_create_staff(cur, body.assignee or DEFAULT_ASSIGNEE))
            if sets:
                cur.execute(f"UPDATE cases SET {', '.join(sets)} WHERE case_id = %s", (*params, cid))
            result = load_cases(cur, cid)[0]
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return result


# ─────────────────────────────
# 차단
# ─────────────────────────────
BLOCK_SELECT = """SELECT b.block_id, b.user_id, u.user_name, b.market, b.alert_id,
                         b.today_amount, b.threshold_amount, b.started_at, b.ended_at
                  FROM blocks b JOIN users u ON u.user_id = b.user_id"""


def ratio_pct(b):
    """당일 누적 ÷ 7일 평균 일 거래대금 (%). 기준 금액이 평균의 1%라서 누적 ÷ 기준과 같다."""
    th = float(b["threshold_amount"])
    return round(float(b["today_amount"]) / th, 2) if th else 0.0


@router.get("/blocks/active")
def blocks_active(conn=Depends(get_db)):
    """진행 중인 차단 [{user, market, ratio_pct, blocked_until}] (해제 시각 빠른 순)."""
    now = now_kst()
    with conn.cursor() as cur:
        cur.execute(BLOCK_SELECT + " WHERE b.started_at <= %s AND b.ended_at > %s ORDER BY b.ended_at",
                    (now, now))
        rows = cur.fetchall()
    return [{"block_id": b["block_id"], "user": b["user_name"], "user_id": b["user_id"],
             "market": b["market"], "ratio_pct": ratio_pct(b),
             "blocked_at": iso(b["started_at"]), "blocked_until": iso(b["ended_at"]),
             "message": f"{b['user_name']}의 거래가 차단되었습니다."} for b in rows]


@router.get("/blocks/history")
def blocks_history(limit: int = Query(20, ge=1, le=500), conn=Depends(get_db)):
    """끝난 차단 [{user, market, ratio_pct, blocked_at, released_at, reason: auto|manual}] (최신순).

    10분을 다 채우지 못하고 끝났으면 수동 해제(manual)로 본다.
    """
    now = now_kst()
    with conn.cursor() as cur:
        cur.execute(BLOCK_SELECT + " WHERE b.ended_at <= %s ORDER BY b.ended_at DESC LIMIT %s", (now, limit))
        rows = cur.fetchall()
    full = blocking.BLOCK_DURATION - timedelta(seconds=1)
    return [{"block_id": b["block_id"], "user": b["user_name"], "user_id": b["user_id"],
             "market": b["market"], "ratio_pct": ratio_pct(b),
             "blocked_at": iso(b["started_at"]), "released_at": iso(b["ended_at"]),
             "reason": "manual" if b["ended_at"] - b["started_at"] < full else "auto"} for b in rows]


class ReleaseIn(BaseModel):
    market: Optional[str] = None  # 비우면 그 사용자의 모든 진행 중 차단


@router.post("/blocks/{user}/release")
def release_block(user: str, body: ReleaseIn, conn=Depends(get_db)):
    """차단 수동 해제. user는 user_name(user_001) 또는 user_id."""
    now = now_kst()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT user_id, user_name FROM users WHERE user_name = %s OR user_id = %s FOR UPDATE",
                        (user, int(user) if user.isdigit() else -1))
            u = cur.fetchone()
            if not u:
                raise HTTPException(404, f"사용자 {user} 없음")
            released = blocking.release_blocks(cur, u["user_id"], body.market, now)
            if not released:
                raise HTTPException(404, f"{u['user_name']}의 진행 중인 차단이 없습니다")
            for b in released:
                cur.execute("INSERT INTO alert_history (alert_id, action, actor, created_at) "
                            "VALUES (%s, '차단 수동 해제', %s, %s)", (b["alert_id"], DEFAULT_ASSIGNEE, now))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return {"user": u["user_name"], "released": len(released),
            "markets": [b["market"] for b in released], "released_at": iso(now)}


# ─────────────────────────────
# 종목 시세
# ─────────────────────────────
_meta_cache = {"at": 0.0, "date": None, "data": None}
_cache_lock = threading.Lock()


def price_stage(rate):
    r = abs(float(rate))
    for th, stage in PRICE_LEVELS:
        if r >= th:
            return stage
    return "normal"


def read_latest_prices(cur, now):
    """DB latest_prices(collector loop가 1초마다 덮어씀) → {market: row}. PRICES_MAX_AGE_SEC보다 오래된 줄은 뺀다."""
    cur.execute(
        """SELECT market, trade_price, prev_closing_price, signed_change_rate, updated_at FROM latest_prices
           WHERE updated_at >= %s""",
        (now - timedelta(seconds=PRICES_MAX_AGE_SEC),),
    )
    return {r["market"]: r for r in cur.fetchall()}


def market_meta(cur, now):
    """종목 이름·기호·7일 평균 일 거래대금 (1분 캐시, 날짜가 바뀌면 새로)."""
    with _cache_lock:
        if (_meta_cache["data"] is not None and time.time() - _meta_cache["at"] < META_CACHE_SEC
                and _meta_cache["date"] == now.date()):
            return _meta_cache["data"]
    cur.execute("SELECT market, korean_name, symbol FROM markets")
    meta = {}
    for r in cur.fetchall():
        avg_price, days = blocking.avg_daily_trade_price(cur, r["market"], now)
        meta[r["market"]] = dict(r, avg_price=avg_price, avg_days=days)
    with _cache_lock:
        _meta_cache.update(at=time.time(), date=now.date(), data=meta)
    return meta


@router.get("/markets")
def list_markets(conn=Depends(get_db)):
    """종목별 현재가 [{market, name, trade_price, prev_closing_price, signed_change_rate, stage}].

    현재가 = DB latest_prices (collector loop가 1초마다 덮어씀, source "LIVE"). 대시보드는 이 API를 1초마다 부른다.
    없거나 PRICES_MAX_AGE_SEC(10초)보다 오래됐으면 DB의 마지막 1분 시세 (source "API"/"CSV").
    시세가 아직 없으면 trade_price 0(화면에서 '가격 미수집'), stage normal.
    7일 평균 일 거래대금·차단 기준 금액도 같이 준다 (차단 관리·더미 거래 생성기용).
    """
    now = now_kst()
    with conn.cursor() as cur:
        meta = market_meta(cur, now)
        live = read_latest_prices(cur, now)
        db_rows = {}
        if any(m not in live for m in meta):
            cur.execute(
                """SELECT t.market, t.trade_price, t.prev_closing_price, t.signed_change_rate,
                          t.level, t.collected_at, t.source
                   FROM tickers t JOIN (SELECT market, MAX(collected_at) AS last FROM tickers GROUP BY market) x
                     ON x.market = t.market AND x.last = t.collected_at"""
            )
            db_rows = {r["market"]: r for r in cur.fetchall()}
    out = []
    for market in MARKETS + [m for m in meta if m not in MARKETS]:
        m = meta.get(market)
        if not m:
            continue
        lt, r = live.get(market), db_rows.get(market, {})
        if lt:
            price, prev, rate = f(lt["trade_price"]), f(lt["prev_closing_price"]), f(lt["signed_change_rate"])
            stage, at, source = price_stage(rate), iso(lt["updated_at"]), "LIVE"
        else:
            price, prev, rate = f(r.get("trade_price")), f(r.get("prev_closing_price")), f(r.get("signed_change_rate"))
            stage, at, source = (r.get("level") or "NORMAL").lower(), iso(r.get("collected_at")), r.get("source")
        avg_price = m["avg_price"]
        out.append({
            "market": market,
            "name": m["korean_name"],
            "symbol": m["symbol"],
            "trade_price": float(price or 0),
            "prev_closing_price": float(prev or 0),
            "signed_change_rate": float(rate or 0),
            "stage": stage,
            "collected_at": at,
            "source": source,
            "avg_trade_price_7d": f(avg_price),
            "block_threshold": f(avg_price * blocking.BLOCK_RATIO) if avg_price else None,
        })
    return out


@router.get("/markets/{market}/history")
def market_history(market: str, days: int = Query(7, ge=1, le=90), conn=Depends(get_db)):
    """종목 일자별 시세 [{date, open, close, high, low, volume, trade_value}] (오늘 포함 최근 N일, 오름차순).

    open  = 그날 일 캔들의 전일 종가
    close = 다음 날 일 캔들의 전일 종가 → 없으면 그날 마지막 1분 시세 → 없으면 0('미수집')
    high/low = 그날 1분 시세의 최고/최저 (없으면 0)
    volume, trade_value = 일 캔들 누적 거래량·거래대금 (오늘처럼 캔들이 없으면 0)
    """
    today = day_start(now_kst()).date()
    dates = [today - timedelta(days=days - 1 - i) for i in range(days)]
    with conn.cursor() as cur:
        cur.execute("SELECT market FROM markets WHERE market = %s", (market,))
        if not cur.fetchone():
            raise HTTPException(404, f"market {market} 없음")
        cur.execute(
            """SELECT candle_date_kst AS d, prev_closing_price, candle_acc_trade_price, candle_acc_trade_volume
               FROM daily_candles WHERE market = %s AND candle_date_kst BETWEEN %s AND %s""",
            (market, dates[0], today + timedelta(days=1)),
        )
        candles = {r["d"]: r for r in cur.fetchall()}
        cur.execute(
            """SELECT DATE(collected_at) AS d, MAX(trade_price) AS hi, MIN(trade_price) AS lo,
                      MAX(collected_at) AS last_at, MIN(collected_at) AS first_at
               FROM tickers WHERE market = %s AND collected_at >= %s GROUP BY d""",
            (market, dates[0]),
        )
        ticks = {r["d"]: r for r in cur.fetchall()}
        edge = {}
        for d, t in ticks.items():
            cur.execute("""SELECT collected_at, trade_price, prev_closing_price FROM tickers
                           WHERE market = %s AND collected_at IN (%s, %s)""", (market, t["first_at"], t["last_at"]))
            for r in cur.fetchall():
                # 그날 시세가 1건뿐이면 첫 값 = 마지막 값
                if r["collected_at"] == t["first_at"]:
                    edge[(d, "first")] = r
                if r["collected_at"] == t["last_at"]:
                    edge[(d, "last")] = r

    out = []
    for d in dates:
        c, nxt, t = candles.get(d), candles.get(d + timedelta(days=1)), ticks.get(d)
        open_ = f(c["prev_closing_price"]) if c else (f(edge[(d, "first")]["prev_closing_price"]) if t else 0)
        if nxt:
            close = f(nxt["prev_closing_price"])
        elif t:
            close = f(edge[(d, "last")]["trade_price"])
        else:
            close = 0
        out.append({
            "date": d.isoformat(),
            "open": open_ or 0,
            "close": close or 0,
            "high": f(t["hi"]) if t else 0,
            "low": f(t["lo"]) if t else 0,
            "volume": f(c["candle_acc_trade_volume"]) if c else 0,
            "trade_value": f(c["candle_acc_trade_price"]) if c else 0,
        })
    return out


# ─────────────────────────────
# 인프라 상태
# ─────────────────────────────
@router.get("/infra/status")
def infra_status(conn=Depends(get_db)):
    """인프라 화면. 로컬 단계에서는 실제로 잴 수 있는 것만 채운다.

    - detector·DB·수집기 상태: 실제 측정 (DB 응답 시간, 마지막 수집 시각)
    - dashboard: 이 서버에서는 확인할 수 없어 환경변수 DASHBOARD_STATUS 값 (기본 ok)
    - HPA·파드: 쿠버네티스 안이면 API 서버에서 읽은 실제 값 (k8s_status.py), 밖이면 이 서버 1개 기준 고정값
    - 플랫폼: 환경변수 값
    """
    now = now_kst()
    t0 = time.perf_counter()
    with conn.cursor() as cur:
        cur.execute("SELECT VERSION() AS v")
        db_version = cur.fetchone()["v"]
        db_ms = round((time.perf_counter() - t0) * 1000)
        cur.execute("SELECT MAX(collected_at) AS last FROM tickers WHERE source = 'API'")
        last = cur.fetchone()["last"]
        cur.execute("""SELECT COUNT(DISTINCT collected_at) AS n FROM tickers
                       WHERE source = 'API' AND collected_at > %s""", (now - timedelta(hours=24),))
        minutes_24h = cur.fetchone()["n"]
    age = (now - last).total_seconds() if last else None
    col_status = "ok" if age is not None and age <= 120 else "slow" if age is not None and age <= 600 else "down"
    version = os.environ.get("APP_VERSION", "local")
    k8s = k8s_status.read_status()
    return {
        "services": [
            {"key": "dashboard", "name": "dashboard (nginx)", "role": "정적 화면 · API 프록시",
             "status": os.environ.get("DASHBOARD_STATUS", "ok"), "latency_ms": 0,
             "version": os.environ.get("DASHBOARD_VERSION", version), "checked_at": iso(now)},
            {"key": "detector", "name": "detector (FastAPI)", "role": "이상 감지 · REST API", "status": "ok",
             "latency_ms": db_ms, "version": version, "checked_at": iso(now)},
            {"key": "db", "name": "DB", "role": "알림 저장소",
             "status": "ok" if db_ms < 100 else "slow", "latency_ms": db_ms,
             "version": f"MySQL {db_version}", "checked_at": iso(now)},
            {"key": "collector", "name": "수집 CronJob", "role": "빗썸 시세 수집 (1분 주기)",
             "status": col_status, "latency_ms": round(age * 1000) if age is not None else 0,
             "version": version, "checked_at": iso(last) if last else iso(now)},
        ],
        "collector": {
            "source": "빗썸 Public API",
            "last_collected_at": iso(last) if last else iso(now),
            "success_rate_24h": round(min(minutes_24h, 1440) / 1440 * 100, 1),
            "next_run_at": iso((last or now) + timedelta(minutes=1)),
        },
        # 쿠버네티스 안이면 API 서버에서 읽은 실제 값, 밖(로컬)이거나 실패하면 고정값
        "hpa": k8s["hpa"] if k8s else {
            "current": int(os.environ.get("HPA_CURRENT", "1")), "desired": int(os.environ.get("HPA_CURRENT", "1")),
            "min": int(os.environ.get("HPA_MIN", "1")), "max": int(os.environ.get("HPA_MAX", "3")),
            "cpu_pct": 0, "target_pct": int(os.environ.get("HPA_TARGET", "60"))},
        "pods": k8s["pods"] if k8s else [{"name": POD_NAME, "node": socket.gethostname(), "status": "Running",
                                          "restarts": 0, "cpu_m": 0, "mem_mi": 0}],
        "k8s_live": bool(k8s),
        "platform": {
            "region": os.environ.get("PLATFORM_REGION", "로컬 PC"),
            "cluster": os.environ.get("PLATFORM_CLUSTER", "-"),
            "deploy": os.environ.get("PLATFORM_DEPLOY", "-"),
            "last_sync_at": iso(datetime.fromtimestamp(STARTED_AT, KST).replace(tzinfo=None, microsecond=0)),
            "sync_status": os.environ.get("PLATFORM_SYNC", "로컬 실행"),
        },
    }
