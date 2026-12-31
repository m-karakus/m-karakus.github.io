# ETL enerji ölçümü — tekrar üretilebilir lab

Bu dizin, blog yazısı [Veri Boru Hattının Karbonu](/blog/etl-karbon-ayak-izi) için
kullanılan ölçüm kodunun tamamıdır. Amaç: **full-refresh** ile **incremental**
yüklemenin CPU, duvar süresi, okunan/yazılan veri ve (modele dayalı) CO2 farkını
aynı veri ve aynı dönüşümle ölçmek.

## Düzenek

- Kaynak: `stg_orders` (3M satır, 100 gün; her gün ~%1 yeni kayıt + ~%0,3 geç gelen
  güncelleme). Dönüşüm iki modda da aynı: `amount * 1.06`, `UPPER(status)`.
- Hedef: `fact_orders` (PK: `id`).
  - **full**: hedefi baştan yazar, kaynağın gün sonuna kadarki tüm satırlarını okur.
  - **incr**: son `window-days` (varsayılan 3) günün değişenlerini okur, PK üzerinden
    `INSERT ... ON CONFLICT(id) DO UPDATE` ile birleştirir.
- Her koşudan sonra iki hedefin `COUNT(*)` ve `SUM(amount_try)` değerleri karşılaştırılır;
  koşular yalnızca **eşdeğerlerse** sayılır.
- Her koşu ayrı bir süreçte çalışır; `time.perf_counter`, `getrusage` (user+sys CPU),
  `/proc/self/io` (`rchar`/`wchar`) ölçülür. Özet = 10 koşunun medyanı.
- İkinci motor: DuckDB 2.0.1 — kaynak Parquet (ZSTD), 4 iş parçacığı.

## Çalıştırma

```bash
# SQLite
python3 prepare.py --rows 3000000 --days 100 --dir . --seed-date 2024-02-20
python3 run_bench.py --rows 3000000 --runs 10 --out results/results_3m.json

# Pencere duyarlılığı (1/7/14/30 gün)
python3 run_bench.py --rows 3000000 --runs 5 --window-days 7 --out results/results_win7.json

# DuckDB (ayrı bir venv'de duckdb kurulu olmalı)
python3 duck_prepare.py 2024-02-20
python3 duck_run.py --runs 10 --out results/results_duck.json

# Tablolar + enerji/CO2 hesabı + grafik
python3 compute.py
python3 make_charts.py
```

`compute.py` sabitleri: CCF vCPU katsayıları (GCP 0.71/4.26 W, AWS 0.74/3.50 W),
Türkiye şebeke karbon yoğunluğu (Ember via OWID): 2024 → 469.74, 2025 → 474.74 gCO2e/kWh.
Enerji = CPU-saat × (MinW + util × (MaxW − MinW)), util = 1.0.

## Ölçüm ortamı

Intel Core i7-4600U (2 çekirdek / 4 iş parçacığı, 2013), 7 GB RAM, Linux 6.8,
Python 3.14.9, SQLite 3.53.1, DuckDB 2.0.1. RAPL enerji sayacı root olmadan
okunamadığı için enerji **modele** dayalıdır (bkz. yazıdaki sınırlar bölümü).
