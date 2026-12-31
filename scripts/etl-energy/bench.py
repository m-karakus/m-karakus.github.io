#!/usr/bin/env python3
"""Tek günlük ETL koşusu: full-refresh vs incremental (SQLite, aynı dönüşüm).

Kullanım:
  python3 bench.py --mode full|incr --source source.db --target dwh.db --day-date 2024-02-10
"""
import argparse, json, resource, sqlite3, time
from datetime import date as _date, timedelta

DDL = """
CREATE TABLE {name} (
    id INTEGER PRIMARY KEY, customer_id INTEGER, order_date TEXT,
    amount_try REAL, status TEXT, region TEXT, updated_at TEXT
)
"""

TRANSFORM = """
SELECT id, customer_id, order_date, ROUND(amount * 1.06, 2) AS amount_try,
       UPPER(status) AS status, region, updated_at
FROM src.stg_orders
"""

def read_io():
    d = {}
    with open("/proc/self/io") as f:
        for line in f:
            k, v = line.split(":")
            d[k.strip()] = int(v)
    return d

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["full", "incr"], required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--target", required=True)
    ap.add_argument("--day-date", required=True)   # YYYY-MM-DD
    ap.add_argument("--window-days", type=int, default=3)
    args = ap.parse_args()

    io0 = read_io()
    u0 = resource.getrusage(resource.RUSAGE_SELF)
    t0 = time.perf_counter()

    con = sqlite3.connect(args.target)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.execute(f"ATTACH DATABASE '{args.source}' AS src")

    day_end = args.day_date + "T23:59:59"
    since = (_date.fromisoformat(args.day_date) - timedelta(days=args.window_days)).isoformat() + "T00:00:00"

    if args.mode == "full":
        con.executescript(f"DROP TABLE IF EXISTS fact_orders;{DDL.format(name='fact_orders')}")
        cur = con.execute(f"INSERT INTO fact_orders {TRANSFORM} "
                          "WHERE +updated_at <= ?", (args.day_date + "T23:59:59",))
        rows = cur.rowcount
        con.commit()
    else:
        cur = con.execute(
            f"INSERT INTO fact_orders {TRANSFORM} "
            "WHERE updated_at >= ? AND updated_at <= ? "
            "ON CONFLICT(id) DO UPDATE SET "
            "customer_id=excluded.customer_id, order_date=excluded.order_date, "
            "amount_try=excluded.amount_try, status=excluded.status, "
            "region=excluded.region, updated_at=excluded.updated_at "
            "WHERE excluded.updated_at > fact_orders.updated_at",
            (since, day_end),
        )
        rows = cur.rowcount
        con.commit()

    con.execute("DETACH DATABASE src")
    con.close()

    wall = time.perf_counter() - t0
    u1 = resource.getrusage(resource.RUSAGE_SELF)
    io1 = read_io()
    print(json.dumps({
        "mode": args.mode, "day": args.day_date, "rows_processed": rows,
        "wall_s": round(wall, 3),
        "cpu_s": round((u1.ru_utime - u0.ru_utime) + (u1.ru_stime - u0.ru_stime), 3),
        "maxrss_mb": round(u1.ru_maxrss / 1024, 1),
        "wchar_mb": round((io1["wchar"] - io0["wchar"]) / 1e6, 1),
        "rchar_mb": round((io1["rchar"] - io0["rchar"]) / 1e6, 1),
    }))

if __name__ == "__main__":
    main()
