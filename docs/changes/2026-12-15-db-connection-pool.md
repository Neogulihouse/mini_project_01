# detector DB 연결 재사용 (CPU 절감)

커밋: (아래 커밋 참고)

## 요청
| 순서 | 요청 원문 | 해석 |
|---|---|---|
| 1 | "이 설정값(cpu request 100m / limit 500m)을 유지한채로 cpu사용량을 좀 더 낮추는 방법은 없어? 실시간으로 더미 데이터를 계속 넣고 싶은데" | 1초 실시간 더미·대시보드는 그대로 두고 was CPU를 줄여, 강의 기본 request 100m에서도 평소에 HPA가 늘어나지 않게 |

## 원인 (측정)
- 1분 요청: `POST /api/trades` 118, `POST /api/dummy/prices` 60, 기타 16 → 초당 약 3건에 CPU 49m
- was 파드 안에서 측정 (RDS, 50~200회 평균)

| 방식 | CPU / 요청 | 걸린 시간 |
|---|---|---|
| 요청마다 새 연결 (전) | 약 12 ms | 약 27 ms |
| 열린 연결로 쿼리 | 약 0.13 ms | 약 0.9 ms |
| 풀에서 빌린 연결 (후) | 약 0.25 ms | - |

→ CPU 대부분이 쿼리가 아니라 **연결 맺기**에 쓰였다.

## 바꾼 내용
### `detector/db.py`
원래:
```python
def get_db():
    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()
```
바꾼 코드 (요약):
```python
_pool = queue.LifoQueue(maxsize=POOL_SIZE)   # DB_POOL_SIZE, 기본 8

def get_db():
    conn = _borrow()          # 풀에서 꺼내 ping(reconnect=True), 없으면 새로 연결
    try:
        yield conn
    except Exception:
        _close(conn)          # 에러 난 연결은 버림
        raise
    else:
        _give_back(conn)      # rollback() 후 풀에 반납, 풀이 차면 닫음
```
- 반납할 때 `rollback()`이 꼭 필요하다. `autocommit=False` + REPEATABLE READ라서, 안 하면 재사용한 연결이 예전 스냅샷을 계속 읽는다.
- `SET time_zone = '+09:00'`은 연결마다 한 번 설정되고, 다시 연결할 때도 `init_command`로 다시 적용된다.
- 모든 API가 `Depends(get_db)`를 쓰므로 다른 파일은 안 바꿨다. (`main.py` 시작 시 마이그레이션은 `get_connection()`을 그대로 씀)

## 검증 (was 파드 안, 임시 파일로, 쓰기 없음)
| 확인 | 방법 | 결과 |
|---|---|---|
| 최신 값 읽기 | 수집기가 1초마다 바꾸는 `latest_prices.updated_at`을 같은 풀 연결로 2.5초 간격 두 번 읽음 | 10:36:14 → 10:36:16, 같은 연결 재사용 |
| 끊긴 연결 복구 | 풀에 든 연결을 강제로 close 후 사용 | 자동 재연결, 쿼리 성공 |
| CPU | 200회 평균 | 0.25 ms / 요청 |

## 확인 못 한 것
- 로컬 MySQL이 꺼져 있어 `tests.test_api`는 돌리지 않음
- 배포 후 실제 Pod CPU 변화는 아래 "배포 후"에 적음

## 배포 후 (2026-12-15)
- CI `8ff07ba` 배포 → 같은 부하(거래 2건/초, 더미 1건/초) + 대시보드 알림 2건/초에서 was CPU **49m → 약 20m**, 에러 로그 없음
- CD `9d1d5a4`: was CPU request 250m → **100m** (강의 기본값)으로 되돌림. 교체 후에도 HPA replica 1개 유지, CPU 21%/60%
