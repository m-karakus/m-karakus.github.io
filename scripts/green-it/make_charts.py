#!/usr/bin/env python3
"""Yeşil IT yazısı grafikleri → static/img/green-it/*.png"""
import json
import pathlib
from datetime import datetime, timezone

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = pathlib.Path(__file__).resolve().parent
RES = ROOT / "results"
OUT = ROOT.parent.parent / "static" / "img" / "green-it"
OUT.mkdir(parents=True, exist_ok=True)

BG, FG, GRID = "#0b1020", "#e6edf3", "#2a3550"
BLUE, ORANGE, GREEN, PURPLE = "#58a6ff", "#f0883e", "#3fb950", "#a371f7"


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
    uk = json.loads((RES / "uk_analysis.json").read_text())
    sched = json.loads((RES / "scheduler_24h.json").read_text())

    prof = uk["profile"]
    xs = [p[0] for p in prof]
    ys = [p[1] for p in prof]
    idx = list(range(len(xs)))

    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.2), dpi=150, facecolor=BG)

    ax = axes[0]
    ax.plot(idx, ys, color=BLUE, lw=2)
    ax.fill_between(idx, 0, ys, color=BLUE, alpha=0.12)
    ax.axvspan(5, 8, color=GREEN, alpha=0.18)
    ax.axvspan(32, 35, color=ORANGE, alpha=0.18)
    ax.text(6.0, max(ys) * 0.45, "en temiz\n02:30–04:00", color=GREEN, fontsize=7)
    ax.text(24.0, max(ys) * 0.45, "en kirli\n16:00–17:30", color=ORANGE, fontsize=7)
    ticks = idx[::4] + [idx[-1]]
    ax.set_xticks(ticks)
    ax.set_xticklabels([xs[i] for i in ticks], rotation=45, fontsize=7)
    ax.set_ylim(0, max(ys) * 1.15)
    style(ax, "Birleşik Krallık gün içi karbon profili (8 gün medyanı)",
          "Saat (GMT)", "gCO2e / kWh")

    ax = axes[1]
    sl = sched["slots"]
    t0 = datetime.fromisoformat(sl[0]["from"].replace("Z", "+00:00"))
    hx, hy = [], []
    for s in sl:
        t = (datetime.fromisoformat(s["from"].replace("Z", "+00:00")) - t0).total_seconds() / 3600
        hx.append(t)
        hy.append(s["g"])
    ax.plot(hx, hy, color=PURPLE, lw=2, label="canlı 24 saat tahmini")
    prof_map = {p[0]: p[1] for p in uk["profile"]}
    typical = [prof_map.get(s["from"][11:16], uk["median"]) for s in sl]
    ax.plot(hx, typical, color=BLUE, lw=1.3, ls="--", alpha=0.8,
            label="8 günün saatlik medyanı")
    ax.scatter([0], [sched["now"]["g"]], color=FG, zorder=5, s=30)
    ax.annotate("şimdi", (0, sched["now"]["g"]), textcoords="offset points",
                xytext=(4, 8), color=FG, fontsize=7)
    ax.legend(facecolor=BG, edgecolor=GRID, fontsize=7, labelcolor=FG)
    style(ax, "Bu gece (31 Ara 18:30Z): temiz saat gece yarısı değil",
          "Şu andan itibaren saat", "gCO2e / kWh")

    fig.tight_layout()
    fig.savefig(OUT / "karbon-profili.png", facecolor=BG)
    fig.savefig(OUT / "karbon-profili.svg", facecolor=BG)

    # --- kaldıraçlar ---
    s = json.loads((RES / "summary.json").read_text())
    sc = s["scenarios"]
    fig, ax = plt.subplots(figsize=(8.6, 4.0), dpi=150, facecolor=BG)
    labels = ["Soğuk build\nen kirli saat (UK)", "Soğuk build\nen temiz saat (UK)",
              "Sıcak önbellek\n(medyan saat, UK)", "Sıcak önbellek\n+ işin yarısını hiç koşmama",
              "Soğuk build\n(Türkiye şebekesi)", "Sıcak önbellek\n(Türkiye şebekesi)"]
    vals = [sc["cold_uk_worst"], sc["cold_uk_best"], sc["warm_uk_median"],
            sc["warm_uk_median_skip_half"], sc["cold_tr"], sc["warm_tr"]]
    colors = [ORANGE, ORANGE, GREEN, GREEN, BLUE, BLUE]
    bars = ax.barh(labels, vals, color=colors, height=0.6)
    ax.bar_label(bars, fmt="%.3f kg", color=FG, fontsize=8, padding=3)
    ax.set_xlim(0, max(vals) * 1.22)
    ax.invert_yaxis()
    style(ax, "50 CI koşusu/gün ile yıllık CO2e (kendi blog build'im)", "kg CO2e / yıl", "")
    fig.tight_layout()
    fig.savefig(OUT / "kaldiraclar.png", facecolor=BG)
    fig.savefig(OUT / "kaldiraclar.svg", facecolor=BG)
    print("yazıldı:", OUT)


if __name__ == "__main__":
    main()
