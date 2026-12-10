"""DB 연결. 접속 정보는 환경변수로 받는다 (쿠버네티스에서는 Secret으로 주입)."""
import os

import pymysql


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
        init_command="SET time_zone = '+09:00'",  # 모든 시각은 KST
    )


def get_db():
    """FastAPI 의존성: 요청마다 연결을 열고 끝나면 닫는다."""
    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()
