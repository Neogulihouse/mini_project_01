"""백엔드 한 번에 실행: detector 서버 + collector 수집기를 같이 띄운다 (로컬 실행용).

레포 폴더에서:
  python run_backend.py                  서버 + 실시간 수집 (1초마다 빗썸 현재가 → DB latest_prices → 대시보드,
                                         1분마다 DB 저장·급등락 판정, 하루 1번 일 캔들)
  python run_backend.py --collector demo 서버 + 12/5 폭락 재생(1분치를 1초씩, 지금 시각으로) → 시연용
  python run_backend.py --collector none 서버만 (docs/backend-test.md 순서대로 확인할 때)

- 화면: http://localhost:8000/   API 문서: http://localhost:8000/docs
- 종료: Ctrl+C (서버·수집기 둘 다 꺼진다)
- DB 비밀번호는 DB_PASSWORD 환경변수가 없으면 실행할 때 물어본다 (화면에 안 보임)
- DB나 테이블이 없으면 db/schema.sql, db/seed.sql을 자동으로 넣는다 (있는 데이터는 그대로)

쿠버네티스에서는 이 파일을 쓰지 않는다. detector는 Deployment, collector는 Deployment 1개(loop)로 따로 돈다.
(detector Pod가 여러 개로 늘어날 때 수집기까지 같이 늘어나면 시세를 중복으로 넣기 때문)
"""
import argparse
import getpass
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REQUIRED_TABLES = {"markets", "tickers", "daily_candles", "users", "trades",
                   "staff", "alerts", "blocks", "alert_history", "cases",
                   "dummy_prices", "dummy_tickers", "latest_prices"}
# (예전 DB의 trades에 더미 컬럼을 추가하는 건 detector가 시작할 때 한다: detector/migrate.py)
DEMO_MARKETS = ["KRW-BTC", "KRW-ETH", "KRW-DOGE"]


def log(msg):
    print(f"[run_backend] {msg}", flush=True)


# ─────────────────────────────
# DB 접속 정보·준비
# ─────────────────────────────
def ask_password():
    pw = os.environ.get("DB_PASSWORD")
    while True:
        if pw:
            try:
                pw.encode("latin-1")
                return pw
            except UnicodeEncodeError:
                log("DB_PASSWORD에 한글이 들어 있어요. 예시 글자 말고 실제 MySQL root 비밀번호를 넣어 주세요.")
        pw = getpass.getpass("MySQL 비밀번호 (입력해도 화면에 안 보여요): ")


def connect(env, database=None, multi=False):
    import pymysql
    from pymysql.constants import CLIENT
    return pymysql.connect(
        host=env["DB_HOST"], port=int(env["DB_PORT"]), user=env["DB_USER"], password=env["DB_PASSWORD"],
        database=database, charset="utf8mb4", autocommit=True,
        client_flag=CLIENT.MULTI_STATEMENTS if multi else 0,
    )


def run_sql_file(env, path):
    sql = path.read_text(encoding="utf-8")
    conn = connect(env, multi=True)
    try:
        with conn.cursor() as cur:
            cur.execute(sql)
            while cur.nextset():
                pass
    finally:
        conn.close()


def prepare_db(env):
    """접속 확인 → DB·테이블이 없으면 schema.sql, 종목이 없으면 seed.sql을 넣는다."""
    import pymysql
    try:
        conn = connect(env)
    except pymysql.err.OperationalError as e:
        code = e.args[0]
        if code == 1045:
            log("MySQL 비밀번호가 틀렸어요 (Access denied). DB_PASSWORD를 확인해 주세요.")
        else:
            log(f"MySQL에 접속할 수 없어요: {e}")
            log("MySQL 서버가 켜져 있는지 확인: cmd에서  sc query MySQL80  → RUNNING 이어야 해요.")
        sys.exit(1)
    with conn.cursor() as cur:
        cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = %s", (env["DB_NAME"],))
        tables = {r[0].lower() for r in cur.fetchall()}
    conn.close()

    missing = REQUIRED_TABLES - tables
    if missing:
        log(f"없는 테이블 {sorted(missing)} → db/schema.sql 적용 (있는 테이블·데이터는 그대로)")
        run_sql_file(env, ROOT / "db" / "schema.sql")
    conn = connect(env, env["DB_NAME"])
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM markets")
        if cur.fetchone()[0] == 0:
            log("종목이 없음 → db/seed.sql 적용")
            run_sql_file(env, ROOT / "db" / "seed.sql")
    conn.close()
    log(f"DB 준비 완료 ({env['DB_USER']}@{env['DB_HOST']}:{env['DB_PORT']}/{env['DB_NAME']})")


# ─────────────────────────────
# 하위 프로세스 (출력 앞에 이름 붙이기)
# ─────────────────────────────
def start(name, args, cwd, env):
    proc = subprocess.Popen(
        [sys.executable, *args], cwd=cwd, env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
    )

    def pump():
        for raw in proc.stdout:
            print(f"[{name}] {raw.decode('utf-8', 'replace').rstrip()}", flush=True)

    threading.Thread(target=pump, daemon=True).start()
    return proc


def stop(procs):
    for _, p in procs:
        if p.poll() is None:
            p.terminate()
    for _, p in procs:
        try:
            p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            p.kill()


def main():
    parser = argparse.ArgumentParser(description="detector 서버 + collector 수집기 같이 실행")
    parser.add_argument("--collector", choices=["loop", "demo", "none"], default="loop",
                        help="loop: 실시간 수집(기본) / demo: 12/5 폭락 재생 / none: 서버만")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--demo-date", default="2026-12-05", help="demo로 재생할 날짜 (API/ 폴더 CSV)")
    parser.add_argument("--demo-speed", type=float, default=1.0, help="demo: 1분치당 대기 초 (1 이상)")
    args = parser.parse_args()

    env = dict(os.environ)
    env.setdefault("DB_HOST", "localhost")
    env.setdefault("DB_PORT", "3306")
    env.setdefault("DB_USER", "root")
    env.setdefault("DB_NAME", "coin_alert")
    env["DB_PASSWORD"] = ask_password()
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    prepare_db(env)

    procs = [("detector", start("detector", ["-m", "uvicorn", "main:app", "--host", "127.0.0.1",
                                             "--port", str(args.port)], ROOT / "detector", env))]
    if args.collector == "loop":
        procs.append(("collector", start("collector", ["main.py", "loop"], ROOT / "collector", env)))
    elif args.collector == "demo":
        for m in DEMO_MARKETS:
            csv_path = ROOT / "API" / f"{m}_분별데이터.csv"
            procs.append((f"demo {m}", start(f"demo {m}", [
                "main.py", "replay", "--csv", str(csv_path), "--market", m, "--date", args.demo_date,
                "--time", "live", "--speed", str(args.demo_speed)], ROOT / "collector", env)))

    log(f"화면 http://localhost:{args.port}/   API 문서 http://localhost:{args.port}/docs   (종료: Ctrl+C)")
    try:
        while True:
            time.sleep(1)
            det = procs[0][1]
            if det.poll() is not None:
                log(f"detector 서버가 종료됐어요 (코드 {det.returncode}). 위 [detector] 로그를 확인해 주세요.")
                break
            for name, p in procs[1:]:
                if p.poll() is not None and not getattr(p, "_reported", False):
                    p._reported = True
                    log(f"{name} 종료 (코드 {p.returncode}). 서버는 계속 켜져 있어요.")
    except KeyboardInterrupt:
        log("종료 중...")
    finally:
        stop(procs)
        log("서버·수집기를 모두 껐어요.")


if __name__ == "__main__":
    main()
