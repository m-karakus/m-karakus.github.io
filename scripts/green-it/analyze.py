#!/usr/bin/env python3
"""Birleşik Krallık (National Grid ESO) karbon yoğunluğu verisi: gün içi profil + en iyi/en kötü pencere."""
import json, pathlib, statistics
from datetime import datetime, timezone, timedelta

P = pathlib.Path(__file__).parent
data = json.loads((P / "raw_week.json").read_text())["data"]
rows = []
for s in data:
    a = s["intensity"]["actual"]
    if a is None:
        a = s["intensity"]["forecast"]
    frm = datetime.fromisoformat(s["from"].replace("Z", "+00:00"))
    rows.append({"t": frm, "g": a, "forecast": s["intensity"]["forecast"], "idx": s["intensity"]["index"]})

# UTC -> Europe/London (aralıkta GMT = UTC+0, yaz saati yok)
by_slot = {}
for r in rows:
    key = r["t"].strftime("%H:%M")
    by_slot.setdefault(key, []).append(r["g"])
prof = {k: statistics.median(v) for k, v in by_slot.items()}
ordered = sorted(prof.items())
print("Gün içi profil (GMT, medyan gCO2/kWh), 8 gün:")
for k, v in ordered:
    bar = "#" * int(v / 4)
    print(f"  {k}  {v:5.1f}  {bar}")

print("\nEn temiz 3 slot:", sorted(ordered, key=lambda x: x[1])[:3])
print("En kirli 3 slot:", sorted(ordered, key=lambda x: x[1])[-3:])
vals = [r["g"] for r in rows]
print("\nTüm 8 gün: min", min(vals), "maks", max(vals), "medyan", statistics.median(vals),
      "ort", round(statistics.mean(vals), 1))

# günlük min/maks
days = {}
for r in rows:
    days.setdefault(r["t"].date(), []).append(r["g"])
print("\nGünlük min–maks aralığı:")
for d, v in sorted(days.items()):
    print(f"  {d} {min(v)}–{max(v)}  (maks/min = {max(v)/min(v):.2f}×)")

# hafta içi / hafta sonu
wd = [r["g"] for r in rows if r["t"].weekday() < 5]
we = [r["g"] for r in rows if r["t"].weekday() >= 5]
print(f"\nHafta içi medyan {statistics.median(wd):.1f} · hafta sonu medyan {statistics.median(we):.1f}")

# en iyi 2 saatlik pencere (4 slot) — gün içi profilden
best = min(
    ((sum(prof[ordered[(i + j) % len(ordered)][0]] for j in range(4)) / 4,
      ordered[i][0], ordered[(i + 3) % len(ordered)][0])
     for i in range(len(ordered)))
)
worst = max(
    ((sum(prof[ordered[(i + j) % len(ordered)][0]] for j in range(4)) / 4,
      ordered[i][0], ordered[(i + 3) % len(ordered)][0])
     for i in range(len(ordered)))
)
print(f"\nEn iyi 2 saatlik pencere: {best[1]}–{best[2]} (ort {best[0]:.1f} gCO2/kWh)")
print(f"En kötü 2 saatlik pencere: {worst[1]}–{worst[2]} (ort {worst[0]:.1f} gCO2/kWh)")
print(f"Oran: {worst[0]/best[0]:.2f}×")

out = {
    "slots": len(rows), "days": len(days),
    "min": min(vals), "max": max(vals), "median": statistics.median(vals), "mean": round(statistics.mean(vals), 1),
    "weekday_median": statistics.median(wd), "weekend_median": statistics.median(we),
    "profile": ordered,
    "best_2h": {"start": best[1], "end": best[2], "mean": round(best[0], 1)},
    "worst_2h": {"start": worst[1], "end": worst[2], "mean": round(worst[0], 1)},
    "ratio_2h": round(worst[0] / best[0], 2),
    "daily": {str(d): [min(v), max(v)] for d, v in sorted(days.items())},
}
(P / "uk_analysis.json").write_text(json.dumps(out, ensure_ascii=False, indent=2))
print("\nyazıldı: uk_analysis.json")
