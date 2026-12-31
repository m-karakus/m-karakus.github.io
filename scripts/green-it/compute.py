#!/usr/bin/env python3
"""Yeşil IT yazısı: CI işi enerjisi + karbon-duyarlı zamanlama kazancı.

Girdiler (bu dizin):
  results/uk_analysis.json     – 8 günlük UK gün içi karbon profili (National Grid ESO)
  results/scheduler_24h.json   – canlı zamanlayıcı koşusu (24 saat ufku)
  results/ci_measure.json      – Docusaurus build: soğuk vs sıcak önbellek (3'er koşu)
Model: Cloud Carbon Footprint vCPU katsayıları (GCP 0.71–4.26 W, AWS 0.74–3.50 W).
Şebeke: TR 474.74 gCO2e/kWh (Ember 2025); UK değerleri ölçümden.
"""
import json
import pathlib
import statistics

ROOT = pathlib.Path(__file__).resolve().parent
RES = ROOT / "results"
W_GCP = 4.26
W_AWS = 3.50
GRID_TR = 474.74
RUNS_PER_DAY = 50
DAYS = 365


def wh(cpu_s, w=W_GCP):
    return cpu_s / 3600 * w


def gco2(cpu_s, grid, w=W_GCP):
    return wh(cpu_s, w) / 1000 * grid


def main():
    uk = json.loads((RES / "uk_analysis.json").read_text())
    sched = json.loads((RES / "scheduler_24h.json").read_text())
    ci = json.loads((RES / "ci_measure.json").read_text())

    cold = [r for r in ci if r["mode"] == "cold"]
    warm = [r for r in ci if r["mode"] == "warm"]
    cold_cpu = statistics.median(r["cpu_s"] for r in cold)
    warm_cpu = statistics.median(r["cpu_s"] for r in warm)
    cold_wall = statistics.median(r["wall_s"] for r in cold)
    warm_wall = statistics.median(r["wall_s"] for r in warm)

    out = {
        "ci": {
            "cold_cpu_s": cold_cpu, "warm_cpu_s": warm_cpu,
            "cold_wall_s": cold_wall, "warm_wall_s": warm_wall,
            "cpu_ratio": round(cold_cpu / warm_cpu, 2),
            "wall_ratio": round(cold_wall / warm_wall, 2),
            "cold_wh": round(wh(cold_cpu), 4), "warm_wh": round(wh(warm_cpu), 4),
            "cold_g_tr": round(gco2(cold_cpu, GRID_TR), 4),
            "warm_g_tr": round(gco2(warm_cpu, GRID_TR), 4),
            "cold_g_uk_best": round(gco2(cold_cpu, uk["best_2h"]["mean"]), 4),
            "cold_g_uk_worst": round(gco2(cold_cpu, uk["worst_2h"]["mean"]), 4),
        },
        "uk": uk,
        "scheduler": {k: sched[k] for k in ("run_at", "deadline_hours", "now", "best", "worst")},
        "sched_slots": sched["slots"],
    }

    print("## CI işi (Docusaurus build, bu blog)\n")
    print(f"- soğuk önbellek: {cold_wall:.1f} s duvar · {cold_cpu:.1f} CPU-s → "
          f"{wh(cold_cpu):.4f} Wh → TR {gco2(cold_cpu, GRID_TR):.4f} g · UK(43.5) {gco2(cold_cpu, 43.5):.4f} g")
    print(f"- sıcak önbellek: {warm_wall:.1f} s duvar · {warm_cpu:.1f} CPU-s → "
          f"{wh(warm_cpu):.4f} Wh → TR {gco2(warm_cpu, GRID_TR):.4f} g")
    print(f"- oran: CPU {cold_cpu/warm_cpu:.1f}× · duvar {cold_wall/warm_wall:.1f}×")

    print("\n## Zamanlama (8 günlük UK profili)\n")
    print(f"- en iyi 2 saat {uk['best_2h']['start']}–{uk['best_2h']['end']} "
          f"({uk['best_2h']['mean']} g/kWh) vs en kötü {uk['worst_2h']['start']}–{uk['worst_2h']['end']} "
          f"({uk['worst_2h']['mean']}) → {uk['ratio_2h']}×")
    print(f"- hafta içi {uk['weekday_median']} vs hafta sonu {uk['weekend_median']} g/kWh")
    print(f"- canlı koşu: şimdi {sched['now']['g']} → seçilen {sched['best']['start'][11:16]}Z "
          f"({sched['best']['mean_g']:.1f}); en kötü {sched['worst']['start'][11:16]}Z "
          f"({sched['worst']['mean_g']:.1f}) → {sched['worst']['mean_g']/sched['best']['mean_g']:.2f}×")

    # --- yıllık senaryolar: 50 build/gün ---
    runs = RUNS_PER_DAY * DAYS
    scen = {
        "cold_uk_worst": gco2(cold_cpu, uk["worst_2h"]["mean"]) * runs / 1000,
        "cold_uk_best": gco2(cold_cpu, uk["best_2h"]["mean"]) * runs / 1000,
        "warm_uk_median": gco2(warm_cpu, uk["median"]) * runs / 1000,
        "warm_uk_median_skip_half": gco2(warm_cpu, uk["median"]) * runs / 2 / 1000,
        "cold_tr": gco2(cold_cpu, GRID_TR) * runs / 1000,
        "warm_tr": gco2(warm_cpu, GRID_TR) * runs / 1000,
    }
    print("\n## Yıllık (50 build/gün = 18.250 koşu)\n")
    for k, v in scen.items():
        print(f"- {k}: {v:.3f} kg CO2e")
    out["scenarios"] = {k: round(v, 4) for k, v in scen.items()}
    out["assumptions"] = {"runs_per_day": RUNS_PER_DAY, "days": DAYS, "w_gcp": W_GCP,
                          "w_aws": W_AWS, "grid_tr": GRID_TR}

    (RES / "summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=2))
    print("\nsummary.json yazıldı")


if __name__ == "__main__":
    main()
