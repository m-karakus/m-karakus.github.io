#!/usr/bin/env python3
"""DuckDB günlük koşuları: full vs incr, eşdeğerlik doğrulaması ile."""
import argparse, datetime, json, pathlib, statistics, subprocess, sys
import duckdb


def checksum(db):
    con = duckdb.connect(db, read_only=True)
    try:
        return con.execute("SELECT COUNT(*), ROUND(SUM(amount_try), 2) FROM fact_orders").fetchone()
    finally:
        con.close()


def run(mode, parquet, db, day, window):
    out = subprocess.run(
        [sys.executable, "duck_bench.py", "--mode", mode, "--parquet", parquet,
         "--db", db, "--day-date", day, "--window-days", str(window)],
        capture_output=True, text=True, check=True)
    return json.loads(out.stdout.strip().splitlines()[-1])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed-date", default="2024-02-20")
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--window-days", type=int, default=3)
    ap.add_argument("--out", default="results_duck.json")
    a = ap.parse_args()
    root = pathlib.Path(".")
    parquet = str(root / "source.parquet")
    seed = datetime.date.fromisoformat(a.seed_date)
    recs = []
    for i in range(1, a.runs + 1):
        day = (seed + datetime.timedelta(days=i)).isoformat()
        rf = run("full", parquet, str(root / "duck_full.duckdb"), day, a.window_days)
        ri = run("incr", parquet, str(root / "duck_incr.duckdb"), day, a.window_days)
        cf, ci = checksum(root / "duck_full.duckdb"), checksum(root / "duck_incr.duckdb")
        rf["equivalent"] = ri["equivalent"] = (cf == ci)
        recs.append([rf, ri])
        print(day, "full", rf["cpu_s"], "| incr", ri["cpu_s"], "| eşdeğer", cf == ci, cf, ci, flush=True)

    def agg(i, k):
        v = [r[i][k] for r in recs]
        return {"median": round(statistics.median(v), 3), "mean": round(statistics.mean(v), 3),
                "min": min(v), "max": max(v)}

    summary = {
        "engine": "duckdb", "runs": a.runs, "window_days": a.window_days,
        "all_equivalent": all(r[0]["equivalent"] for r in recs),
        "full": {k: agg(0, k) for k in ("wall_s", "cpu_s", "maxrss_mb", "wchar_mb", "rchar_mb")},
        "incr": {k: agg(1, k) for k in ("wall_s", "cpu_s", "maxrss_mb", "wchar_mb", "rchar_mb")},
        "raw": recs,
    }
    pathlib.Path(a.out).write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(json.dumps({k: summary[k] for k in ("all_equivalent", "full", "incr")}, indent=1)[:1200])


if __name__ == "__main__":
    main()
