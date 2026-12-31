#!/usr/bin/env python3
"""Ölçüm sonuçlarını (results/*.json) tabloya ve enerji/CO2 hesabına çevirir.

Enerji modeli: Cloud Carbon Footprint (CCF) vCPU katsayıları
  Average Watts = MinWatts + util * (MaxWatts - MinWatts)
  GCP: 0.71 / 4.26 W, AWS: 0.74 / 3.50 W  (util=1.0 → tam yüklü çekirdek = MaxWatts)
Şebeke karbon yoğunluğu (Ember via Our World in Data):
  Türkiye 2025: 474.74 gCO2e/kWh ; 2024: 469.74 gCO2e/kWh

Çıktı: terminale markdown tablolar + results/summary.json
"""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent
RES = ROOT / "results"

W_GCP_MAX = 4.26      # W / vCPU (CCF, GCP)
W_GCP_MIN = 0.71
W_AWS_MAX = 3.50      # W / vCPU (CCF, AWS)
W_AWS_MIN = 0.74
GRID_TR_2025 = 474.74  # gCO2e/kWh (Ember via OWID)
GRID_TR_2024 = 469.74
HOURS_YEAR = 24 * 365


def load(name):
    return json.loads((RES / name).read_text())


def med(d, mode, key):
    return d[mode][key]["median"]


def wh(cpu_s, watts):
    return cpu_s / 3600 * watts


def gco2(cpu_s, watts=W_GCP_MAX, grid=GRID_TR_2025):
    return wh(cpu_s, watts) / 1000 * grid


def main():
    sqlite_3m = load("results_3m.json")
    duck_3m = load("results_duck.json")
    scale = {300_000: load("results_scale300000.json"),
             1_000_000: load("results_scale1000000.json"),
             3_000_000: load("results_3m.json"),
             10_000_000: load("results_scale10000000.json")}
    windows = {1: load("results_win1.json"), 7: load("results_win7.json"),
               14: load("results_win14.json"), 30: load("results_win30.json")}

    out = {}

    # --- 1. ana karşılaştırma (SQLite 3M) ---
    f, i = "full", "incr"
    main_tbl = {
        "sqlite_3m_cpu_s": [med(sqlite_3m, f, "cpu_s"), med(sqlite_3m, i, "cpu_s")],
        "sqlite_3m_wall_s": [med(sqlite_3m, f, "wall_s"), med(sqlite_3m, i, "wall_s")],
        "sqlite_3m_wchar_mb": [med(sqlite_3m, f, "wchar_mb"), med(sqlite_3m, i, "wchar_mb")],
        "sqlite_3m_rchar_mb": [med(sqlite_3m, f, "rchar_mb"), med(sqlite_3m, i, "rchar_mb")],
        "sqlite_3m_rows": [med(sqlite_3m, f, "rows_processed"), med(sqlite_3m, i, "rows_processed")],
        "duck_3m_cpu_s": [med(duck_3m, f, "cpu_s"), med(duck_3m, i, "cpu_s")],
        "duck_3m_wall_s": [med(duck_3m, f, "wall_s"), med(duck_3m, i, "wall_s")],
        "duck_3m_wchar_mb": [med(duck_3m, f, "wchar_mb"), med(duck_3m, i, "wchar_mb")],
        "duck_3m_rchar_mb": [med(duck_3m, f, "rchar_mb"), med(duck_3m, i, "rchar_mb")],
    }
    out["main"] = main_tbl

    def ratio(a, b):
        return round(a / b, 1)

    print("## Ana karşılaştırma (3M satır, 10 koşu medyanı)\n")
    for eng, lbl in (("sqlite", "SQLite (satır deposu)"), ("duck", "DuckDB (kolonar)")):
        print(f"### {lbl}\n")
        print("| Ölçüm | Full-refresh | Incremental | Oran |")
        print("| --- | ---: | ---: | ---: |")
        rows = [
            ("İşlenen satır", f"{eng}_3m_rows", "{:,.0f}", "×"),
            ("CPU süresi (s)", f"{eng}_3m_cpu_s", "{:.3f}", "×"),
            ("Duvar süresi (s)", f"{eng}_3m_wall_s", "{:.3f}", "×"),
            ("Yazılan veri (MB)", f"{eng}_3m_wchar_mb", "{:.1f}", "×"),
            ("Okunan veri (MB)", f"{eng}_3m_rchar_mb", "{:.1f}", "×"),
        ]
        for label, key, fmt, _ in rows:
            if key not in main_tbl:
                continue
            a, b = main_tbl[key]
            if b:
                print(f"| {label} | {fmt.format(a)} | {fmt.format(b)} | {ratio(a, b)}× |")
        print()

    # --- 2. ölçek ---
    print("## Ölçek (SQLite, 3 günlük pencere, koşu medyanı)\n")
    print("| Kaynak satır | Full CPU (s) | Incr CPU (s) | Oran | Full yazma (MB) | Incr yazma (MB) | Full/Incr CPU |")
    print("| ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    scale_rows = {}
    for n, d in scale.items():
        fc, ic = med(d, f, "cpu_s"), med(d, i, "cpu_s")
        fw, iw = med(d, f, "wchar_mb"), med(d, i, "wchar_mb")
        scale_rows[n] = {"full_cpu_s": fc, "incr_cpu_s": ic,
                         "full_wchar_mb": fw, "incr_wchar_mb": iw}
        print(f"| {n:,} | {fc:.3f} | {ic:.3f} | {ratio(fc, ic)}× | {fw:.1f} | {iw:.1f} | {ratio(fw, iw)}× |")
    print()
    out["scale"] = scale_rows

    # --- 3. pencere duyarlılığı ---
    print("## Pencere genişliği (3M satır, incremental)\n")
    print("| Pencere (gün) | Incr CPU (s) | Full CPU (s) | Oran |")
    print("| ---: | ---: | ---: | ---: |")
    win_rows = {}
    for w, d in sorted(windows.items()):
        fc, ic = med(d, f, "cpu_s"), med(d, i, "cpu_s")
        win_rows[w] = {"full_cpu_s": fc, "incr_cpu_s": ic}
        print(f"| {w} | {ic:.3f} | {fc:.3f} | {ratio(fc, ic)}× |")
    print()
    out["windows"] = win_rows

    # --- 4. enerji ve CO2 ---
    print("## Enerji ve CO2\n")
    base_rows = []
    for eng in ("sqlite", "duck"):
        for mode, lbl in ((f, "Full-refresh"), (i, "Incremental")):
            cpu = med(sqlite_3m if eng == "sqlite" else duck_3m, mode, "cpu_s")
            e_gcp = wh(cpu, W_GCP_MAX)
            e_aws = wh(cpu, W_AWS_MAX)
            c_gcp = gco2(cpu, W_GCP_MAX)
            base_rows.append({
                "engine": eng, "mode": lbl, "cpu_s": cpu,
                "wh_gcp": round(e_gcp, 5), "wh_aws": round(e_aws, 5),
                "gco2_gcp_g": round(c_gcp, 6),
            })
            print(f"- {eng} {lbl}: CPU {cpu:.3f} s → {e_gcp:.5f} Wh (GCP 4.26 W/vCPU) "
                  f"→ {c_gcp:.6f} g CO2e (TR 2025 şebeke)")
    out["energy_per_run"] = base_rows

    # yıllık senaryolar
    cpu_f, cpu_i = med(sqlite_3m, f, "cpu_s"), med(sqlite_3m, i, "cpu_s")
    scenarios = []
    for label, tables, rows_in_table, factor in (
        ("1 tablo, saatlik, 3M satır", 1, 3_000_000, 1),
        ("1.000 tablo, saatlik, 3M satır", 1000, 3_000_000, 1),
        ("10 tablo, saatlik, 1 milyar satır (lineer ekstrapolasyon)", 10, 1_000_000_000,
         1_000_000_000 / 3_000_000),
    ):
        runs = HOURS_YEAR * tables
        cf_s = cpu_f * factor * runs
        ci_s = cpu_i * factor * runs
        scenarios.append({
            "label": label, "tables": tables, "rows_per_table": rows_in_table,
            "full_cpu_hours": round(cf_s / 3600, 1), "incr_cpu_hours": round(ci_s / 3600, 1),
            "full_kwh": round(cf_s / 3600 * W_GCP_MAX / 1000, 3),
            "incr_kwh": round(ci_s / 3600 * W_GCP_MAX / 1000, 3),
            "full_kgco2": round(cf_s / 3600 * W_GCP_MAX / 1000 * GRID_TR_2025 / 1000, 3),
            "incr_kgco2": round(ci_s / 3600 * W_GCP_MAX / 1000 * GRID_TR_2025 / 1000, 3),
        })
        print(f"- {label}: full {cf_s/3600:,.0f} CPU-h ({cf_s/3600*W_GCP_MAX/1000:,.1f} kWh) vs "
              f"incr {ci_s/3600:,.0f} CPU-h ({ci_s/3600*W_GCP_MAX/1000:,.1f} kWh)")
    out["scenarios"] = scenarios

    # AWS katsayısıyla aralık (GCP vs AWS)
    print(f"\nKatsayı aralığı: GCP {W_GCP_MAX} W/vCPU, AWS {W_AWS_MAX} W/vCPU; "
          f"şebeke {GRID_TR_2024} (2024) – {GRID_TR_2025} (2025) gCO2e/kWh")

    (RES / "summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=2))
    print("\nsummary.json yazıldı")


if __name__ == "__main__":
    main()
