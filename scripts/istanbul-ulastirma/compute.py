#!/usr/bin/env python3
"""İstanbul toplu taşıma optimizasyon yazısı: özet sayılar + grafikler.

Girdi: demand_wd.json (İBB Ocak 2024, hat×saat hafta içi ort. yolcu),
       results/iett_schedule.json (İETT RouteDetail kalkışları),
       results/solver_compare.json (4 çözücü karşılaştırması)
Çıktı: static/img/istanbul-ulastirma/*.png + results/summary.json
"""
import json, math, pathlib
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent
RES = ROOT / "results"
OUT = ROOT.parent.parent / "static" / "img" / "istanbul-ulastirma"
OUT.mkdir(parents=True, exist_ok=True)
CAP = 85

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

BG, FG, GRID = "#0b1020", "#e6edf3", "#2a3550"
BLUE, ORANGE, GREEN, PURPLE, RED = "#58a6ff", "#f0883e", "#3fb950", "#a371f7", "#f85149"


def style(ax, title, xlabel, ylabel):
    ax.set_facecolor(BG)
    ax.set_title(title, color=FG, fontsize=11, pad=10)
    ax.set_xlabel(xlabel, color=FG, fontsize=9)
    ax.set_ylabel(ylabel, color=FG, fontsize=9)
    ax.tick_params(colors=FG, labelsize=8)
    ax.grid(True, color=GRID, lw=0.6, alpha=0.7)
    for s in ax.spines.values():
        s.set_color(GRID)


def main():
    demand = json.loads((ROOT / "demand_wd.json").read_text())
    sched = json.loads((RES / "iett_schedule.json").read_text())
    compare = json.loads((RES / "solver_compare.json").read_text())
    freq = json.loads((RES / "freq_optimization.json").read_text())

    D = {}
    for ln, h, pax in demand:
        D.setdefault(ln, {})[int(h)] = pax
    lines = [ln for ln in D if ln in sched and sched[ln] and ln not in ("34", "34A")]
    lines = [ln for ln in lines
             if sum(D[ln].values()) / max(sum(int(v) for v in sched[ln]["is_gunu"].values()), 1) <= 200]

    hrs = list(range(24))
    dem_h = np.zeros(24)
    trip_h = np.zeros(24)
    for ln in lines:
        base = {int(h): int(n) for h, n in sched[ln]["is_gunu"].items()}
        for h in hrs:
            if base.get(h, 0) >= 1:
                dem_h[h] += D[ln].get(h, 0)
                trip_h[h] += base[h]

    # ---- chart 1: saatlik talep vs arz ----
    fig, ax = plt.subplots(figsize=(9.6, 4.3), dpi=150, facecolor=BG)
    ax.bar(hrs, dem_h, color=BLUE, alpha=0.75, width=0.72, label="Yolcu (hat×saat toplamı)")
    ax.set_ylabel("Hafta içi yolcu", color=FG, fontsize=9)
    ax2 = ax.twinx()
    ax2.plot(hrs, trip_h, color=ORANGE, lw=2.2, marker="o", ms=3, label="Planlı sefer")
    ax2.set_ylabel("Sefer / saat (iki yön)", color=ORANGE, fontsize=9)
    ax2.tick_params(colors=FG, labelsize=8)
    ax.tick_params(colors=FG, labelsize=8)
    ax.set_xticks(hrs)
    ax.set_xticklabels([f"{h:02d}" for h in hrs], rotation=45, fontsize=7)
    ax.set_facecolor(BG)
    ax.grid(True, color=GRID, lw=0.5, alpha=0.6, axis="y")
    for s in ax.spines.values():
        s.set_color(GRID)
    for s in ax2.spines.values():
        s.set_color(GRID)
    ax.set_title("26 otobüs hattı toplamı: saatlik talep ve planlı sefer (hafta içi ort.)", color=FG, fontsize=10, pad=10)
    ax.set_xlabel("Saat", color=FG, fontsize=9)
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    leg = ax.legend(h1 + h2, l1 + l2, facecolor=BG, edgecolor=GRID, fontsize=8, loc="upper left")
    for t in leg.get_texts():
        t.set_color(FG)
    fig.tight_layout()
    fig.savefig(OUT / "saatlik-talep-arz.png", facecolor=BG)
    fig.savefig(OUT / "saatlik-talep-arz.svg", facecolor=BG)
    plt.close(fig)

    # ---- chart 2: çözücüler (süre bar + skor) ----
    names = ["numpy greedy", "SciPy milp\n(HiGHS)", "OR-Tools\nCP-SAT", "SciPy SLSQP\n(sürekli)"]
    times = [compare["greedy"]["s"], compare["scipy-milp-higs"]["s"],
             compare["cp-sat"]["s"], compare["scipy-slsqp"]["s"]]
    scores = [compare["greedy"]["score"], compare["scipy-milp-higs"]["score"],
              compare["cp-sat"]["score"], compare["scipy-slsqp"]["score"]]
    base_score = compare["baseline"]["score"]
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.2), dpi=150, facecolor=BG)

    ax = axes[0]
    bars = ax.bar(names, times, color=[GREEN, GREEN, BLUE, RED], width=0.55)
    ax.set_yscale("log")
    ax.bar_label(bars, fmt="%.2f s", color=FG, fontsize=8, padding=3)
    ax.set_ylim(0.02, max(times) * 4)
    style(ax, "Çözüm süresi (saniye, log ölçek)", "", "")
    ax.tick_params(axis="x", labelsize=7)

    ax = axes[1]
    labels = ["Mevcut plan", "CP-SAT", "SciPy milp", "Greedy"]
    vals = [base_score, compare["cp-sat"]["score"], compare["scipy-milp-higs"]["score"],
            compare["greedy"]["score"]]
    bars = ax.bar(labels, vals, color=[ORANGE, BLUE, GREEN, GREEN], width=0.55)
    ax.bar_label(bars, labels=[f"{v/1e6:.2f}M" for v in vals], color=FG, fontsize=8, padding=3)
    ax.set_ylim(0, base_score * 1.18)
    style(ax, "Amaç değeri: bekleme + 100 × kapasite aşımı", "", "skor (düşük iyi)")
    ax.tick_params(axis="x", labelsize=7)
    fig.tight_layout()
    fig.savefig(OUT / "cozucu-karsilastirma.png", facecolor=BG)
    fig.savefig(OUT / "cozucu-karsilastirma.svg", facecolor=BG)
    plt.close(fig)

    # ---- kapasite duyarlılığı: araç başına yolcu varsayımı ----
    cells = []
    for ln in lines:
        base = {int(h): int(n) for h, n in sched[ln]["is_gunu"].items()}
        for h, pax in D[ln].items():
            if base.get(h, 0) >= 1:
                cells.append((pax, base[h]))
    total_pax = sum(p for p, _ in cells)
    total_trips = sum(t for _, t in cells)
    caps = [85, 100, 150, 200]
    sens = []
    for cap in caps:
        excess = sum(max(0.0, p - t * cap) for p, t in cells)
        need = sum(math.ceil(p / cap) for p, t in cells)
        sens.append({"kapasite": cap, "asiri_yolcu": round(excess),
                     "asiri_pay": round(100 * excess / total_pax, 1),
                     "gerekli_sefer": need,
                     "sefer_fark_pct": round(100 * (need / total_trips - 1), 1)})
        print("cap", cap, sens[-1])

    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.0), dpi=150, facecolor=BG)
    ax = axes[0]
    bars = ax.bar([str(c["kapasite"]) for c in sens], [c["asiri_pay"] for c in sens],
                  color=[RED, ORANGE, GREEN, BLUE], width=0.55)
    ax.bar_label(bars, fmt="%.1f%%", color=FG, fontsize=9, padding=3)
    ax.set_ylim(0, max(c["asiri_pay"] for c in sens) * 1.2)
    style(ax, "Kapasite üstü yolcu payı (araç başına yolcu)", "Araç kapasitesi (yolcu)", "%")
    ax = axes[1]
    bars = ax.bar([str(c["kapasite"]) for c in sens], [c["sefer_fark_pct"] for c in sens],
                  color=[RED, ORANGE, GREEN, BLUE], width=0.55)
    ax.bar_label(bars, fmt="%+.1f%%", color=FG, fontsize=9, padding=3)
    ax.axhline(0, color=FG, lw=0.8)
    style(ax, "Doluluk ≤ 1,0 için gereken sefer değişimi", "Araç kapasitesi (yolcu)", "%")
    fig.tight_layout()
    fig.savefig(OUT / "kapasite-arac-tipi.png", facecolor=BG)
    fig.savefig(OUT / "kapasite-arac-tipi.svg", facecolor=BG)
    plt.close(fig)

    # ---- sayılar ----
    summary = {
        "hat": len(lines), "yolcu_gunluk": round(float(dem_h.sum())), "sefer_gunluk": int(trip_h.sum()),
        "saatlik": {f"{h:02d}": [round(float(dem_h[h])), int(trip_h[h])] for h in hrs},
        "cozucu": compare,
        "kapasite_duyarliligi": sens,
    }
    (RES / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1))
    print(json.dumps({k: summary[k] for k in ("hat", "yolcu_gunluk", "sefer_gunluk")}, ensure_ascii=False))
    print("grafikler:", OUT)


if __name__ == "__main__":
    main()
