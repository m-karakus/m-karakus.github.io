#!/usr/bin/env python3
"""İstanbul otobüs sefer sıklığı optimizasyonu — gerçek talep + gerçek İETT sefer saatleri.

Girdi:
  demand_wd.json  – hat × saat başına hafta içi ortalama yolcu (İBB saatlik veri, Ocak 2024)
  results/iett_schedule.json – İETT RouteDetail'den iş günü kalkış saatleri (iki yön toplamı)

Model (OR-Tools CP-SAT):
  - Her (hat, saat) için sefer sayısı t ∈ [min..max] seçilir.
  - Amaç: yolcu bekleme süresini (D × 30/t dakika) + aşırı kalabalık cezasını en aza indir.
  - Senaryo A: toplam sefer sayısı (filo) sabit → bekleme süresi kazancı.
  - Senaryo B: bekleme süresi mevcut seviyede kalırken sefer sayısını en aza indir.
"""
import json, math, pathlib
from ortools.sat.python import cp_model

P = pathlib.Path(__file__).parent
CAP = 85            # otobüs kapasitesi (yolcu/sefer)
MAX_LOAD = 1.0      # izin verilen doluluk (ayakta dahil)
METROBUS = {"34", "34A"}

demand = json.loads((P / "demand_wd.json").read_text())
sched = json.loads((P / "results" / "iett_schedule.json").read_text())

D = {}
for line, hour, pax in demand:
    D.setdefault(line, {})[int(hour)] = pax

lines = [ln for ln in D if ln in sched and sched[ln] and ln not in METROBUS]
# veri kalitesi: günlük yolcu/sefer oranı 200'ü aşan hatlarda İETT sefer listesi eksik (ör. 11ÜS 328)
lines = [ln for ln in lines
         if sum(D[ln].values()) / max(sum(int(v) for v in sched[ln]["is_gunu"].values()), 1) <= 200]
# hizmet saatleri: yalnızca planlanmış seferi olan saatler (gece 03:00 talebi servissiz saat)
for ln in lines:
    base = {int(h): int(n) for h, n in sched[ln]["is_gunu"].items()}
    D[ln] = {h: p for h, p in D[ln].items() if base.get(h, 0) >= 1}
lines = sorted(lines, key=lambda l: -sum(D[l].values()))
print(f"hat sayısı: {len(lines)}")


def baseline_trips(ln):
    return {int(h): int(n) for h, n in sched[ln]["is_gunu"].items()}


def metrics(ln, trips):
    wait = 0.0      # yolcu-dakika
    excess = 0.0    # kapasite üstü yolcu
    for h, pax in D[ln].items():
        t = trips.get(h, 0)
        if pax <= 0:
            continue
        wait += pax * (30.0 / t) if t > 0 else pax * 120.0   # sefer yoksa 2 saat bekleme cezası
        excess += max(0.0, pax - t * CAP * MAX_LOAD)
    return wait, excess


def solve_reallocate(ln):
    """Senaryo A: aynı toplam seferle bekleme süresini en aza indir."""
    base = baseline_trips(ln)
    total_trips = sum(base.values())
    m = cp_model.CpModel()
    opts = {}
    for h, pax in D[ln].items():
        b = base.get(h, 0)
        lo = 1 if pax > 0 else 0          # kapasite sert değil: aşım cezalandırılır
        hi = max(lo, b) + 10
        candidates = list(range(lo, hi + 1))
        costs = []
        for t in candidates:
            w = pax * (30.0 / t) if t > 0 else (pax * 120.0 if pax > 0 else 0.0)
            ex = max(0.0, pax - t * CAP * MAX_LOAD)
            costs.append(int(round(w * 10 + ex * 100)))   # 0.1 dk hassasiyet, kalabalık cezası ağır
        sel = [m.NewBoolVar(f"x_{ln}_{h}_{k}") for k in range(len(candidates))]
        m.AddExactlyOne(sel)
        opts[h] = (candidates, sel, costs)
    # toplam sefer kısıtı (ata binen filo sabit)
    m.Add(sum(opts[h][0][i] * opts[h][1][i] for h in opts for i in range(len(opts[h][0]))) == total_trips)
    m.Minimize(sum(opts[h][2][i] * opts[h][1][i] for h in opts for i in range(len(opts[h][2]))))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 5
    status = solver.Solve(m)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None
    out = {}
    for h, (cand, sel, _) in opts.items():
        out[h] = sum(cand[i] for i in range(len(cand)) if solver.Value(sel[i]))
    return out


def solve_min_trips(ln, wait_cap):
    """Senaryo B: bekleme süresi mevcut seviyeyi aşmadan sefer sayısını en aza indir."""
    m = cp_model.CpModel()
    opts = {}
    for h, pax in D[ln].items():
        lo = 1 if pax > 0 else 0
        hi = max(lo, max(baseline_trips(ln).values(), default=1)) + 4
        cand = list(range(lo, hi + 1))
        costs = [int(round((pax * (30.0 / t) if t > 0 else (pax * 120.0 if pax > 0 else 0.0)) * 10)) for t in cand]
        sel = [m.NewBoolVar(f"y_{ln}_{h}_{k}") for k in range(len(cand))]
        m.AddExactlyOne(sel)
        opts[h] = (cand, sel, costs)
    m.Add(sum(opts[h][2][i] * opts[h][1][i] for h in opts for i in range(len(opts[h][2]))) <= int(round(wait_cap * 10)))
    m.Minimize(sum(opts[h][0][i] * opts[h][1][i] for h in opts for i in range(len(opts[h][0]))))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 5
    status = solver.Solve(m)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None
    return {h: sum(cand[i] for i in range(len(cand)) if solver.Value(sel[i]))
            for h, (cand, sel, _) in opts.items()}


rows = []
tot = {"base_wait": 0.0, "base_excess": 0.0, "base_trips": 0,
       "optA_wait": 0.0, "optA_excess": 0.0, "optA_trips": 0,
       "optB_trips": 0, "optB_wait": 0.0, "optB_excess": 0.0}
for ln in lines:
    base = baseline_trips(ln)
    base = {h: t for h, t in base.items() if t >= 1}   # hizmet saatleri
    bw, be = metrics(ln, base)
    bt = sum(base.values())
    a = solve_reallocate(ln)
    aw, ae = metrics(ln, a) if a else (float("nan"), float("nan"))
    b = solve_min_trips(ln, bw) if bw > 0 else None
    bw2, be2 = metrics(ln, b) if b else (float("nan"), float("nan"))
    rows.append({"hat": ln, "talep": round(sum(D[ln].values())), "sefer": bt,
                 "bekleme_dk": round(bw), "asiri_yolcu": round(be),
                 "A_bekleme_dk": round(aw) if a else None, "A_asiri": round(ae) if a else None,
                 "A_sefer": sum(a.values()) if a else None,
                 "B_sefer": sum(b.values()) if b else None,
                 "B_bekleme_dk": round(bw2) if b else None})
    tot["base_wait"] += bw; tot["base_excess"] += be; tot["base_trips"] += bt
    if a:
        tot["optA_wait"] += aw; tot["optA_excess"] += ae; tot["optA_trips"] += sum(a.values())
    else:
        tot["optA_wait"] += bw; tot["optA_excess"] += be; tot["optA_trips"] += bt
    tot["optB_trips"] += sum(b.values()) if b else bt
    tot["optB_wait"] += bw2 if b else bw; tot["optB_excess"] += be2 if b else be

print("\n| Hat | Günlük yolcu | Sefer | Mevcut bekleme (yolcu-dk) | Kapasite üstü yolcu | A: bekleme | A: kazanç |")
for r in rows[:12]:
    gain = (1 - (r["A_bekleme_dk"] or r["bekleme_dk"]) / r["bekleme_dk"]) * 100 if r["bekleme_dk"] else 0
    print(f"| {r['hat']} | {r['talep']:,} | {r['sefer']} | {r['bekleme_dk']:,} | {r['asiri_yolcu']:,} | "
          f"{r['A_bekleme_dk']:,} | {gain:.1f}% |")

summ = {
    "hat_sayisi": len(lines),
    "gunluk_yolcu": int(sum(sum(D[l].values()) for l in lines)),
    "mevcut_toplam_sefer": tot["base_trips"],
    "mevcut_bekleme_yolcu_dk": round(tot["base_wait"]),
    "mevcut_kapasite_ustu_yolcu": round(tot["base_excess"]),
    "A_toplam_sefer": tot["optA_trips"],
    "A_bekleme_yolcu_dk": round(tot["optA_wait"]),
    "A_bekleme_kazanc_yuzde": round(100 * (1 - tot["optA_wait"] / tot["base_wait"]), 1),
    "A_asiri_yolcu": round(tot["optA_excess"]),
    "B_toplam_sefer": tot["optB_trips"],
    "B_sefer_kazanc_yuzde": round(100 * (1 - tot["optB_trips"] / tot["base_trips"]), 1),
    "B_bekleme_yolcu_dk": round(tot["optB_wait"]),
}
print("\nÖZET:", json.dumps(summ, ensure_ascii=False, indent=1))
(P / "results" / "freq_optimization.json").write_text(
    json.dumps({"summary": summ, "rows": rows}, ensure_ascii=False, indent=1))
