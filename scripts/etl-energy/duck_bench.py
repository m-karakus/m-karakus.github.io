#!/usr/bin/env python3
"""DuckDB (kolonar depo) ile aynı iki senaryo: full-refresh vs incremental.

Kaynak: source.parquet (stg_orders). Hedef: duck.db / fact_orders.
  python3 duck_bench.py --mode full|incr --parquet source.parquet --db duck_full.duckdb --day-date 2024-02-21
"""
import argparse, json, resource, time
from datetime import date as _date, timedelta

import duckdb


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
    ap.add_argument("--parquet", required=True)
    ap.add_argument("--db", required=True)
    ap.add_argument("--day-date", required=True)
    ap.add_argument("--window-days", type=int, default=3)
    a = ap.parse_args()

    day_end = a.day_date + "T23:59:59"
    since = (_date.fromisoformat(a.day_date) - timedelta(days=a.window_days)).isoformat() + "T00:00:00"

    io0, u0, t0 = read_io(), resource.getrusage(resource.RUSAGE_SELF), time.perf_counter()
    con = duckdb.connect(a.db)
    con.execute("PRAGMA threads=4")

    select = (f"SELECT id, customer_id, order_date, ROUND(amount * 1.06, 2) AS amount_try, "
              f"UPPER(status) AS status, region, updated_at FROM read_parquet('{a.parquet}')")

    if a.mode == "full":
        con.execute(f"CREATE OR REPLACE TABLE fact_orders AS {select} WHERE updated_at <= ?", [day_end])
        rows = con.execute("SELECT COUNT(*) FROM fact_orders").fetchone()[0]
    else:
        con.execute(f"""
            INSERT INTO fact_orders {select} WHERE updated_at >= ? AND updated_at <= ?
            ON CONFLICT (id) DO UPDATE SET
              customer_id = excluded.customer_id, order_date = excluded.order_date,
              amount_try = excluded.amount_try, status = excluded.status,
              region = excluded.region, updated_at = excluded.updated_at
            WHERE excluded.updated_at > fact_orders.updated_at
        """, [since, day_end])
        rows = con.execute("SELECT COUNT(*) FROM fact_orders").fetchone()[0]
    con.close()

    wall = time.perf_counter() - t0
    u1, io1 = resource.getrusage(resource.RUSAGE_SELF), read_io()
    print(json.dumps({
        "mode": a.mode, "day": a.day_date, "table_rows": rows,
        "wall_s": round(wall, 3),
        "cpu_s": round((u1.ru_utime - u0.ru_utime) + (u1.ru_stime - u0.ru_stime), 3),
        "maxrss_mb": round(u1.ru_maxrss / 1024, 1),
        "wchar_mb": round((io1["wchar"] - io0["wchar"]) / 1e6, 1),
        "rchar_mb": round((io1["rchar"] - io0["rchar"]) / 1e6, 1),
    }))


if __name__ == "__main__":
    main()
