# İstanbul toplu taşıma optimizasyonu — ölçüm labı

Blog yazısı: `/blog/istanbul-ulasim-optimizasyonu`

## Dosyalar

| Dosya | Ne yapar |
| --- | --- |
| `scrape_iett.py` | İETT hat sayfası + `GetScheduledDepartureTimes` → iş günü/cumartesi/pazar kalkışları (HTML entity'leri `html.unescape` ile çözülmeli, yoksa POST 500). |
| `demand_wd.json` | İBB Ocak 2024 saatlik verisinden hat × saat hafta içi ortalama yolcu. |
| `optimize_freq.py` | OR-Tools CP-SAT: hat başına toplam sabit (Senaryo A) / bekleme sabit (Senaryo B). |
| `solver_compare.py` | Aynı modeli 4 yöntemle: CP-SAT, SciPy `milp` (HiGHS), numpy greedy, SciPy SLSQP. |
| `compute.py` | Özet sayılar + `static/img/istanbul-ulastirma/*.png` grafikleri. |
| `results/iett_schedule.json` | Çekilen sefer saatleri (29/30 hat). |
| `results/freq_optimization.json` | Hat bazlı CP-SAT sonuçları. |
| `results/solver_compare.json` | Çözücü karşılaştırması (süre + amaç değeri). |
| `results/extra_metrics.json` | Doluluk / kapasite metrikleri. |

## Ham veri (repoda değil — boyut)

- Saatlik Toplu Ulaşım, Ocak 2024 (1,65 GB): `https://data.ibb.gov.tr/dataset/a6855ce7-4092-40a5-82b5-34cf3c7e36e3/resource/36f60fe4-6054-4660-88a6-bf09db0c1581/download/hourly_transportation_202401.csv`
- Saatlik Trafik Yoğunluk, Eylül 2024 (137 MB): `https://data.ibb.gov.tr/dataset/3ee6d744-5da2-40c8-9cd6-0e3e41f1928f/resource/914cb0b9-d941-4408-98eb-f378519c26f4/download/traffic_density_202409.csv`

## Kurulum / çalıştırma

```bash
pip install ortools scipy numpy matplotlib   # duckdb değil: CSV'yi duckdb ile yükleyin
# 1) talep:  DuckDB'ye yükleyip hat × saat hafta içi ortalaması (aşağıdaki SQL)
# 2) arz:    python scrape_iett.py   (top_lines.json'daki 30 hattı çeker, 1,5 sn arayla)
# 3) çözüm:  python optimize_freq.py && python solver_compare.py
# 4) grafik: python compute.py
```

```sql
SELECT line_name, CAST(transition_hour AS VARCHAR) h,
       sum(number_of_passenger) FILTER (WHERE dayofweek(transition_date) BETWEEN 1 AND 5) / 23.0
FROM read_csv_auto('hourly_transportation_202401.csv', header=true) GROUP BY 1,2 ORDER BY 1,2;
```

## Model

- Amaç: `Σ (yolcu × 30/sefer) + 100 × Σ max(0, yolcu − sefer×85)`; sefer ≥ 1, planlı seferi olmayan saat modele girmez.
- Senaryo A: `Σ sefer = 5.589` (filo sabit). Senaryo B: `Σ bekleme ≤ mevcut`, amaç `Σ sefer` min.
- Dışarıda: metrobüs (34, 34A), 11ÜS (yolcu/sefer 328 → sefer listesi eksik), 132V (404).
- Kapasite 85 yolcu/sefer; bekleme yarı headway varsayımı. Bunlar muhafazakâr ve basit varsayımlar.
