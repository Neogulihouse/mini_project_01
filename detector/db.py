"""DB 연결. 접속 정보는 환경변수로 받는다 (쿠버네티스에서는 Secret으로 주입).

요청마다 새로 연결하면 연결 1번에 CPU 약 12ms가 들어(쿼리 1개는 약 0.13ms) Pod CPU 대부분을
연결 맺기에 쓴다. 그래서 다 쓴 연결을 닫지 않고 Pod 안의 풀에 돌려놓았다가 다음 요청이 다시 쓴다.
"""
import os
import queue

import pymysql

POOL_SIZE = int(os.environ.get("DB_POOL_SIZE", "8"))  # Pod 하나가 쉬는 동안 들고 있는 최대 연결 수
_pool = queue.LifoQueue(maxsize=POOL_SIZE)


def get_connection():
    return pymysql.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=int(os.environ.get("DB_PORT", "3306")),
        user=os.environ.get("DB_USER", "root"),
        password=os.environ.get("DB_PASSWORD", ""),
        database=os.environ.get("DB_NAME", "coin_alert"),
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=False,
        init_command="SET time_zone = '+09:00'",  # 모든 시각은 KST (다시 연결할 때도 적용됨)
    )


def _borrow():
    try:
        conn = _pool.get_nowait()
    except queue.Empty:
        return get_connection()
    try:
        conn.ping(reconnect=True)  # 오래 쉬어서 DB가 끊었으면 다시 연결
        return conn
    except Exception:
        _close(conn)
        return get_connection()


def _close(conn):
    try:
        conn.close()
    except Exception:
        pass


def _give_back(conn):
    # 커밋하지 않은 작업·읽기 스냅샷을 정리해야 다음 요청이 최신 데이터를 본다
    # (autocommit=False + REPEATABLE READ라서, 정리 안 하면 예전 값을 계속 읽는다)
    try:
        conn.rollback()
        _pool.put_nowait(conn)
    except Exception:  # 풀이 꽉 찼거나 연결이 깨졌으면 그냥 닫는다
        _close(conn)


def get_db():
    """FastAPI 의존성: 풀에서 연결을 빌려 주고, 요청이 끝나면 돌려받는다."""
    conn = _borrow()
    try:
        yield conn
    except Exception:
        _close(conn)  # 요청 중 에러가 난 연결은 상태를 믿을 수 없어 버린다
        raise
    else:
        _give_back(conn)
