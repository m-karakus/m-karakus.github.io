#!/usr/bin/env python3
"""DuckDB senaryosu için parquet kaynak + iki hedef DB hazırlar."""
import sys, pathlib, duckdb

seed = sys.argv[1] if len(sys.argv) > 1 else "2024-02-20"
root = pathlib.Path(".")
con = duckdb.connect(str(root / "duck_scratch.duckdb"))
con.execute(f"ATTACH '{root/'source.db'}' AS src (TYPE SQLITE)")
con.execute(
    f"COPY (SELECT id, customer_id, order_date, amount, status, region, updated_at "
    f"FROM src.stg_orders) TO '{root/'source.parquet'}' (FORMAT PARQUET, COMPRESSION ZSTD)"
)
n = con.execute(f"SELECT COUNT(*) FROM read_parquet('{root/'source.parquet'}')").fetchone()[0]
con.execute("DETACH src")
con.close()
con = duckdb.connect(str(root / "duck_scratch.duckdb"))
con.close()
(root / "duck_scratch.duckdb").unlink(missing_ok=True)
(root / "duck_scratch.duckdb.wal").unlink(missing_ok=True)

SELECT = ("SELECT id, customer_id, order_date, ROUND(amount * 1.06, 2) AS amount_try, "
          "UPPER(status) AS status, region, updated_at")
for mode in ("full", "incr"):
    p = root / f"duck_{mode}.duckdb"
    for f in (p, p.with_suffix(".duckdb.wal")):
        f.unlink(missing_ok=True)
    d = duckdb.connect(str(p))
    d.execute(f"""CREATE TABLE fact_orders (
        id BIGINT PRIMARY KEY, customer_id BIGINT, order_date VARCHAR,
        amount_try DOUBLE, status VARCHAR, region VARCHAR, updated_at VARCHAR)""")
    d.execute(f"INSERT INTO fact_orders {SELECT} FROM read_parquet(?) WHERE updated_at <= ?",
              [str(root / "source.parquet"), seed + "T23:59:59"])
    d.close()
print("duckdb hazır:", n, "parquet satırı; seed", seed)
