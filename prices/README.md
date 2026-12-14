# prices/ — (지금은 안 씀)

예전에는 collector가 1초마다 `latest.json`에 현재가를 쓰고 detector가 이 파일을 읽었다.
쿠버네티스에서는 Pod마다 디스크가 달라 collector가 쓴 파일을 detector Pod가 볼 수 없어서,
**현재가는 DB `latest_prices` 테이블**(종목당 1줄, 1초마다 덮어씀)로 옮겼다.

- 쓰는 곳: `collector/prices.py` `write_latest()` (collector `loop`, `tick`)
- 읽는 곳: `detector/dashboard.py` `/api/markets` (10초 넘게 안 바뀌면 `tickers`의 1분 시세)
- 남아 있는 `latest.json`이 있으면 지워도 된다 (`.gitignore` 대상).
