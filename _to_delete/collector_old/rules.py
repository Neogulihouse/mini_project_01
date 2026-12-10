"""알림 판정 규칙. DB·네트워크와 무관한 순수 함수만 둔다 (테스트하기 쉽게)."""

# 전일 종가 대비 변화율 기준 (높은 단계부터 검사)
PRICE_LEVELS = [
    (0.20, "DANGER"),   # 위험 ±20%
    (0.15, "WARNING"),  # 경고 ±15%
    (0.08, "CAUTION"),  # 주의 ±8%
]
NORMAL = "NORMAL"

# 거래량 급증 기준: 전날 거래량이 직전 7일 평균보다 20% 이상 많으면
VOLUME_SURGE_RATE = 0.20
VOLUME_LEVEL = "INFO"


def price_level(signed_change_rate):
    """변화율(0.083 = +8.3%)로 단계를 정한다."""
    rate = abs(float(signed_change_rate))
    for threshold, level in PRICE_LEVELS:
        if rate >= threshold:
            return level
    return NORMAL


def price_alert_type(signed_change_rate):
    return "PRICE_UP" if float(signed_change_rate) > 0 else "PRICE_DOWN"


def is_sustained(level, rate, prev_level, prev_rate):
    """1분 지속 조건: 직전 수집에서도 같은 단계, 같은 방향이었는가."""
    if level == NORMAL or prev_level is None:
        return False
    same_direction = (float(rate) > 0) == (float(prev_rate) > 0)
    return prev_level == level and same_direction


def volume_surge(candles_newest_first):
    """일 캔들 9개(최신순)로 전날 거래량 급증을 판정한다.

    [0] 오늘(진행 중) 제외, [1] 1일 전 = 비교 대상, [2]~[8] 2~8일 전 = 7일 평균.
    반환: (급증 여부, 전날 거래량, 7일 평균, 변화율)
    """
    if len(candles_newest_first) < 9:
        raise ValueError("일 캔들이 9개 필요합니다 (오늘 + 8일)")
    volumes = [float(c["candle_acc_trade_volume"]) for c in candles_newest_first[:9]]
    prev_day = volumes[1]
    avg7 = sum(volumes[2:9]) / 7
    if avg7 <= 0:
        return False, prev_day, avg7, 0.0
    change_rate = prev_day / avg7 - 1
    return change_rate >= VOLUME_SURGE_RATE, prev_day, avg7, change_rate
