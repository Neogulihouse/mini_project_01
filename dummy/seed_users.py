"""더미 사용자 생성: user_001 ~ user_N (is_dummy = 1). 여러 번 실행해도 중복되지 않는다.

실행: python seed_users.py --count 100    (DB_HOST, DB_USER, DB_PASSWORD, DB_NAME 환경변수)
user_id를 1~N으로 고정해서 넣으므로 거래 생성기·Locust가 DB 없이 user_id만으로 거래를 보낼 수 있다.
"""
import argparse
import os

import pymysql


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=100)
    args = parser.parse_args()

    conn = pymysql.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=int(os.environ.get("DB_PORT", "3306")),
        user=os.environ.get("DB_USER", "root"),
        password=os.environ.get("DB_PASSWORD", ""),
        database=os.environ.get("DB_NAME", "coin_alert"),
        charset="utf8mb4",
    )
    try:
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT IGNORE INTO users (user_id, user_name, is_dummy) VALUES (%s, %s, 1)",
                [(i, f"user_{i:03d}") for i in range(1, args.count + 1)],
            )
            inserted = cur.rowcount
        conn.commit()
    finally:
        conn.close()
    print(f"더미 사용자 {args.count}명 준비 (새로 추가 {inserted}명)")


if __name__ == "__main__":
    main()
