"""가격 저장소: prices/latest.json

대시보드는 이 파일에 적힌 현재가를 그대로 보여 준다 (detector가 1초마다 읽음).
  - main: collector가 1초마다 빗썸 현재가를 받아서 덮어쓴다.
  - (branch 예정) 시나리오 파일을 재생해서 덮어쓴다.

형식
{
  "source": "bithumb",
  "updated_at": "2026-12-11T13:50:01+09:00",
  "markets": {
    "KRW-BTC": {"trade_price": 63587000.0, "prev_closing_price": 64792000.0,
                "signed_change_rate": -0.018598, "updated_at": "2026-12-11T13:50:01+09:00"},
    ...
  }
}
"""
import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
PRICES_FILE = Path(os.environ.get("PRICES_FILE", Path(__file__).resolve().parent.parent / "prices" / "latest.json"))


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S+09:00")


def write_latest(tickers, source):
    """현재가 목록을 latest.json에 쓴다. 임시 파일에 쓴 뒤 한 번에 바꿔치기 (읽는 쪽이 반쯤 쓴 파일을 안 보게).

    tickers: [{market, trade_price, prev_closing_price, signed_change_rate}, ...]
    반환: 성공 여부 (Windows에서 읽는 쪽이 파일을 잡고 있으면 잠깐 실패할 수 있어 몇 번 다시 시도)
    """
    now = _iso(datetime.now(KST))
    data = {
        "source": source,
        "updated_at": now,
        "markets": {
            t["market"]: {
                "trade_price": float(t["trade_price"]),
                "prev_closing_price": float(t["prev_closing_price"]),
                "signed_change_rate": float(t["signed_change_rate"]),
                "updated_at": now,
            }
            for t in tickers
        },
    }
    PRICES_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = PRICES_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    for _ in range(5):
        try:
            os.replace(tmp, PRICES_FILE)
            return True
        except PermissionError:
            time.sleep(0.05)
    return False
