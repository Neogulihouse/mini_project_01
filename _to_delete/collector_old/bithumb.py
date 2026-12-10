"""빗썸 Public API 호출 (인증 불필요)."""
import requests

BASE_URL = "https://api.bithumb.com"
TIMEOUT = 5  # 초


def _get(path, params):
    response = requests.get(
        f"{BASE_URL}{path}",
        params=params,
        headers={"accept": "application/json"},
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    return response.json()


def get_tickers(markets):
    """현재가 조회. 여러 종목을 한 번에 받는다.

    반환: [{market, trade_price, prev_closing_price, signed_change_rate, ...}, ...]
    """
    return _get("/v1/ticker", {"markets": ",".join(markets)})


def get_day_candles(market, count=9):
    """일 캔들 조회. 종목 1개씩. 최신순으로 온다 ([0]은 진행 중인 오늘).

    반환: [{candle_date_time_kst, prev_closing_price,
            candle_acc_trade_price, candle_acc_trade_volume, ...}, ...]
    """
    return _get("/v1/candles/days", {"market": market, "count": count})
