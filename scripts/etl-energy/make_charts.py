#!/usr/bin/env python3
"""Ölçüm grafikleri → static/img/etl-energy/*.png (koyu tema, yazı bloğuyla uyumlu)."""
import json
import pathlib

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = pathlib.Path(__file__).resolve().parent
RES = ROOT / "results"
OUT = ROOT.parent.parent / "static" / "img" / "etl-energy"
OUT.mkdir(parents=True, exist_ok=True)

BG = "#0b1020"
FG = "#e6edf3"
GRID = "#2a3550"
FULL = "#f0883e"
INCR = "#58a6ff"


def style(ax, title, xlabel, ylabel):
    ax.set_facecolor(BG)
    ax.set_title(title, color=FG, fontsize=11, pad=10)
    ax.set_xlabel(xlabel, color=FG, fontsize=9)
    ax.set_ylabel(ylabel, color=FG, fontsize=9)
    ax.tick_params(colors=FG, labelsize=8)
    ax.grid(True, color=GRID, linewidth=0.6, alpha=0.7)
    for s in ax.spines.values():
        s.set_color(GRID)


def main():
    s = json.loads((RES / "summary.json").read_text())
    scale = s["scale"]
    sizes = sorted(int(k) for k in scale)
    full_cpu = [scale[str(n)]["full_cpu_s"] for n in sizes]
    incr_cpu = [scale[str(n)]["incr_cpu_s"] for n in sizes]

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), dpi=150, facecolor=BG)

    ax = axes[0]
    ax.loglog(sizes, full_cpu, "o-", color=FULL, lw=2, ms=6, label="Full-refresh")
    ax.loglog(sizes, incr_cpu, "o-", color=INCR, lw=2, ms=6, label="Incremental")
    ax.set_xticks(sizes)
    ax.set_xticklabels(["300 B", "1 M", "3 M", "10 M"])
    style(ax, "SQLite — CPU süresi (log-log)", "Kaynak satır", "CPU saniyesi")
    leg = ax.legend(facecolor=BG, edgecolor=GRID, fontsize=8)
    for t in leg.get_texts():
        t.set_color(FG)
    for n, fc, ic in zip(sizes, full_cpu, incr_cpu):
        ax.annotate(f"{fc/ic:.1f}×", (n, fc), textcoords="offset points", xytext=(0, 8),
                    color=FG, fontsize=8, ha="center")

    ax = axes[1]
    m = s["main"]
    labels = ["SQLite\nCPU", "SQLite\nDuvar", "DuckDB\nCPU", "DuckDB\nDuvar"]
    ratios = [
        m["sqlite_3m_cpu_s"][0] / m["sqlite_3m_cpu_s"][1],
        m["sqlite_3m_wall_s"][0] / m["sqlite_3m_wall_s"][1],
        m["duck_3m_cpu_s"][0] / m["duck_3m_cpu_s"][1],
        m["duck_3m_wall_s"][0] / m["duck_3m_wall_s"][1],
    ]
    bars = ax.bar(labels, ratios, color=[INCR, INCR, "#3fb950", "#3fb950"], width=0.55)
    ax.bar_label(bars, fmt="%.1f×", color=FG, fontsize=9)
    ax.set_ylim(0, max(ratios) * 1.25)
    style(ax, "3M satır — full-refresh kaç kat pahalı?", "", "Full / Incremental")

    fig.tight_layout()
    fig.savefig(OUT / "etl-enerji-olcum.png", facecolor=BG)
    fig.savefig(OUT / "etl-enerji-olcum.svg", facecolor=BG)
    print("yazıldı:", OUT / "etl-enerji-olcum.png")


if __name__ == "__main__":
    main()
