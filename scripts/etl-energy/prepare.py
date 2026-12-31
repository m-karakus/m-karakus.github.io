#!/usr/bin/env python3
"""Kaynak (stg_orders) ve iki hedef DWH kopyası (full-refresh / incremental) üretir.

Günlük desen: 100 gün, her gün tablonun ~%1'i yeni kayıt + eski kayıtlarda ~%0.3 güncelleme.
"""
import argparse, random, sqlite3, datetime, pathlib

DDL = """CREATE TABLE fact_orders (
    id INTEGER PRIMARY KEY, customer_id INTEGER, order_date TEXT,
    amount_try REAL, status TEXT, region TEXT, updated_at TEXT
)"""

STATUSES = ["paid", "pending", "shipped", "cancelled"]
REGIONS = ["Marmara", "Ege", "Akdeniz", "İç Anadolu", "Karadeniz", "Doğu Anadolu", "Güneydoğu"]


def gen_rows(n_rows, days, base=datetime.date(2024, 1, 1)):
    rnd = random.Random(42)
    per_day = max(1, n_rows // days)
    for i in range(1, n_rows + 1):
        day_idx = min(days - 1, (i - 1) // per_day)
        d = base + datetime.timedelta(days=day_idx)
        order_date = d.isoformat()
        # gün sonu partisi: ertesi günün sabahı yüklenir
        updated_at = f"{order_date}T23:{rnd.randint(0,59):02d}:00"
        amount = round(rnd.uniform(50, 5000), 2)
        yield (i, rnd.randint(1, 50000), order_date, amount,
               rnd.choice(STATUSES), rnd.choice(REGIONS), updated_at)


def late_updates(n_rows, days, base=datetime.date(2024, 1, 1), ratio=0.003, seed=7):
    """Geç gelen düzeltmeler: eski kayıtların bir kısmı sonraki günlerde güncellenir."""
    rnd = random.Random(seed)
    per_day = max(1, n_rows // days)
    k = int(n_rows * ratio)
    out = []
    for _ in range(k):
        rid = rnd.randint(1, n_rows)
        day_idx = min(days - 1, (rid - 1) // per_day)
        upd_day = min(days - 1, day_idx + rnd.randint(1, 2))
        u = base + datetime.timedelta(days=upd_day)
        out.append((rid, f"{u.isoformat()}T{rnd.randint(0,23):02d}:{rnd.randint(0,59):02d}:00"))
    return out


def build(path: pathlib.Path, n_rows: int, days: int):
    if path.exists():
        path.unlink()
    con = sqlite3.connect(path)
    con.execute("PRAGMA journal_mode=OFF")
    con.execute("PRAGMA synchronous=OFF")
    con.execute("""CREATE TABLE stg_orders (
        id INTEGER PRIMARY KEY, customer_id INTEGER, order_date TEXT,
        amount REAL, status TEXT, region TEXT, updated_at TEXT)""")
    con.executemany("INSERT INTO stg_orders VALUES (?,?,?,?,?,?,?)", gen_rows(n_rows, days))
    con.executemany("UPDATE stg_orders SET updated_at=? WHERE id=?", late_updates(n_rows, days))
    con.commit()
    con.execute("CREATE INDEX idx_updated ON stg_orders(updated_at)")
    con.commit()
    con.close()


def build_target(path: pathlib.Path, n_rows: int, days: int, mode: str, seed_date: str):
    """Hedef DWH'i di gününden SONRAKI duruma getirir (di = son tamamlanan gün indeksi)."""
    if path.exists():
        path.unlink()
    con = sqlite3.connect(path)
    con.execute("PRAGMA journal_mode=OFF")
    con.execute("PRAGMA synchronous=OFF")
    con.execute(DDL)
    con.commit()
    con.close()
    # kaynakla aynı içerikli başlangıç: di gününe kadar olan veri
    src = sqlite3.connect(path.with_name("source.db"))
    dst = sqlite3.connect(path)
    dst.execute("ATTACH DATABASE ? AS src", (str(path.with_name("source.db")),))
    dst.execute("""
        INSERT INTO fact_orders
        SELECT id, customer_id, order_date, ROUND(amount*1.06,2), UPPER(status), region, updated_at
        FROM src.stg_orders
        WHERE substr(updated_at,1,10) <= ?
    """, (seed_date,))
    dst.commit()
    dst.execute("DETACH DATABASE src")
    dst.close()
    src.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=1_000_000)
    ap.add_argument("--days", type=int, default=100)
    ap.add_argument("--dir", default=".")
    ap.add_argument("--seed-day", type=int, default=50)
    ap.add_argument("--seed-date", default="2024-02-20")
    a = ap.parse_args()
    seed_date = a.seed_date
    d = pathlib.Path(a.dir)
    build(d / "source.db", a.rows, a.days)
    for mode in ("full", "incr"):
        build_target(d / f"dwh_{mode}.db", a.rows, a.days, mode, seed_date)
    print("hazır:", a.rows, "satır,", a.days, "gün")
