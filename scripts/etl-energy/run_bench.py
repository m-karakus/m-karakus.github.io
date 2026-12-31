#!/usr/bin/env python3
"""Günlük koşuları sırayla çalıştırır, iki hedefin aynı içerikte olduğunu doğrular, özet yazar."""
import argparse, datetime, json, pathlib, sqlite3, statistics, subprocess, sys


def checksum(db, table="fact_orders"):
    con = sqlite3.connect(db)
    try:
        return con.execute(f"SELECT COUNT(*), ROUND(SUM(amount_try), 2) FROM {table}").fetchone()
    finally:
        con.close()


def run(mode, source, target, day_date, window_days=3):
    out = subprocess.run(
        [sys.executable, "bench.py", "--mode", mode, "--source", source,
         "--target", target, "--day-date", day_date, "--window-days", str(window_days)],
        capture_output=True, text=True, check=True)
    return json.loads(out.stdout.strip().splitlines()[-1])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, required=True)
    ap.add_argument("--days", type=int, default=100)
    ap.add_argument("--seed-date", default="2024-02-20")
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--out", default="results.json")
    ap.add_argument("--window-days", type=int, default=3)
    a = ap.parse_args()

    root = pathlib.Path(".")
    source = str(root / "source.db")
    seed = datetime.date.fromisoformat(a.seed_date)
    records = []
    for i in range(1, a.runs + 1):
        day = (seed + datetime.timedelta(days=i)).isoformat()
        r_full = run("full", source, str(root / "dwh_full.db"), day, a.window_days)
        r_incr = run("incr", source, str(root / "dwh_incr.db"), day, a.window_days)
        cf = checksum(root / "dwh_full.db")
        ci = checksum(root / "dwh_incr.db")
        r_full["checksum"] = cf
        r_incr["checksum"] = ci
        r_full["equivalent"] = cf == ci
        r_incr["equivalent"] = cf == ci
        records.append((r_full, r_incr))
        print(day, "full", r_full["cpu_s"], "s | incr", r_incr["cpu_s"],
              "s | eşdeğer", cf == ci, cf, ci, flush=True)

    def agg(idx, key):
        vals = [rec[idx][key] for rec in records]
        return {"median": round(statistics.median(vals), 3), "mean": round(statistics.mean(vals), 3),
                "min": min(vals), "max": max(vals)}

    summary = {
        "rows": a.rows, "days": a.days, "runs": a.runs, "seed_date": a.seed_date,
        "all_equivalent": all(rec[0]["equivalent"] and rec[1]["equivalent"] for rec in records),
        "full": {k: agg(0, k) for k in ("wall_s", "cpu_s", "maxrss_mb", "wchar_mb", "rchar_mb", "rows_processed")},
        "incr": {k: agg(1, k) for k in ("wall_s", "cpu_s", "maxrss_mb", "wchar_mb", "rchar_mb", "rows_processed")},
        "raw": [[rec[0], rec[1]] for rec in records],
    }
    pathlib.Path(a.out).write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(json.dumps({k: summary[k] for k in ("rows", "runs", "all_equivalent", "full", "incr")},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
