# prices/ — 가격 저장소

대시보드 시세 카드는 **`latest.json`에 적힌 값을 그대로** 보여 준다 (detector가 1초마다 읽음).

| 누가 씀 | 언제 |
|---|---|
| collector `loop` (`python run_backend.py`) | 1초마다 빗썸 현재가로 덮어씀 |
| collector `tick` | 실행할 때 1번 |

- 파일이 **10초보다 오래되면**(수집기가 꺼짐, `--collector demo/none`) 대시보드는 DB의 마지막 1분 시세를 보여 준다 (`PRICES_MAX_AGE_SEC`).
- 급등락 알림은 collector가 1분마다 이 값을 DB(`tickers`)에 저장한 뒤 그 값으로 판정한다.
- **이 폴더는 실제 시세 전용이다.** 이상거래 차단용 더미 가격은 여기에 쓰지 않고 DB `dummy_prices`·`dummy_tickers`에 따로 저장한다 (`docs/api.md`의 "더미 가격 저장소").
- `latest.json`은 git에 올리지 않는다 (`.gitignore`).

형식
```json
{
  "source": "bithumb",
  "updated_at": "2026-12-11T13:50:01+09:00",
  "markets": {
    "KRW-BTC": {"trade_price": 63587000.0, "prev_closing_price": 64792000.0,
                "signed_change_rate": -0.018598, "updated_at": "2026-12-11T13:50:01+09:00"}
  }
}
```
