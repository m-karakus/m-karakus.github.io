#!/usr/bin/env python3
"""Dört yöntem, aynı model (Senaryo A: toplam sefer sabit, global dağıtım).

  1) OR-Tools CP-SAT      (global toplam kısıtı)
  2) SciPy milp (HiGHS)   (ikili seçim modeli)
  3) Greedy marjinal      (numpy, çözücü yok — seferi en yüksek marjinal faydalı saate ekle)
  4) SciPy SLSQP sürekli  (gevşetme + yuvarlama, eşitlik kısıtlı)

Amaç: bekleme (yolcu-dk) + 100 × kapasite üstü yolcu.
"""
import json, math, pathlib, time
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds, minimize
from scipy.sparse import lil_matrix
from ortools.sat.python import cp_model

P = pathlib.Path(__file__).parent
CAP = 85
PEN = 100.0
D = {}
for line, hour, pax in json.loads((P / "demand_wd.json").read_text()):
    D.setdefault(line, {})[int(hour)] = pax
sched = json.loads((P / "results" / "iett_schedule.json").read_text())

lines = [ln for ln in D if ln in sched and sched[ln] and ln not in ("34", "34A")]
lines = [ln for ln in lines
         if sum(D[ln].values()) / max(sum(int(v) for v in sched[ln]["is_gunu"].values()), 1) <= 200]
cells = []          # (line, hour, pax, base_trips)
for ln in sorted(lines, key=lambda l: -sum(D[l].values())):
    base = {int(h): int(n) for h, n in sched[ln]["is_gunu"].items()}
    for h, pax in sorted(D[ln].items()):
        if base.get(h, 0) >= 1:
            cells.append((ln, h, pax, base[h]))
TOTAL = sum(c[3] for c in cells)
DEMAND = sum(c[2] for c in cells)
print(f"{len(cells)} hat-saat · {len(lines)} hat · toplam sefer {TOTAL} · günlük yolcu {DEMAND:,.0f}")


def score(t, pax):
    return (pax * 30.0 / t if t else pax * 120.0) + PEN * max(0.0, pax - t * CAP)


def evaluate(trips):        # trips: dict (line,hour) -> t
    wait = sum(c[2] * 30.0 / trips[(c[0], c[1])] for c in cells)
    ex = sum(max(0.0, c[2] - trips[(c[0], c[1])] * CAP) for c in cells)
    return wait, ex


base_trips = {(c[0], c[1]): c[3] for c in cells}
bw, be = evaluate(base_trips)
print(f"MEVCUT: bekleme {bw:,.0f} · kapasite üstü {be:,.0f} · skor {bw + PEN*be:,.0f}")

results = {}
# ---------- 1) CP-SAT global ----------
m = cp_model.CpModel()
opts = {}
for ln, h, pax, b in cells:
    cand = list(range(1, max(b, 1) + 11))
    costs = [int(round(score(t, pax) * 10)) for t in cand]
    sel = [m.NewBoolVar(f"x_{ln}_{h}_{k}") for k in range(len(cand))]
    m.AddExactlyOne(sel)
    opts[(ln, h)] = (cand, sel, costs)
m.Add(sum(opts[(c[0], c[1])][0][i] * opts[(c[0], c[1])][1][i]
          for c in cells for i in range(len(opts[(c[0], c[1])][0]))) == TOTAL)
m.Minimize(sum(opts[(c[0], c[1])][2][i] * opts[(c[0], c[1])][1][i]
               for c in cells for i in range(len(opts[(c[0], c[1])][2]))))
t0 = time.perf_counter()
solver = cp_model.CpSolver(); solver.parameters.max_time_in_seconds = 120
solver.parameters.num_search_workers = 4
st = solver.Solve(m)
t_cp = time.perf_counter() - t0
cp_trips = {(ln, h): sum(cand[i] for i in range(len(cand)) if solver.Value(sel[i]))
            for (ln, h), (cand, sel, _) in opts.items()}
w, e = evaluate(cp_trips)
results["cp-sat"] = {"status": solver.StatusName(st), "s": round(t_cp, 2), "wait": round(w), "excess": round(e),
                     "score": round(w + PEN * e)}
print("CP-SAT global:", results["cp-sat"])

# ---------- 2) SciPy milp (HiGHS) ----------
var_idx, costs, rows, cols, vals, lb, ub = [], [], [], [], [], [], []
row = 0
for ln, h, pax, b in cells:
    cand = list(range(1, max(b, 1) + 11))
    idxs = []
    for t in cand:
        var_idx.append((ln, h, t)); costs.append(score(t, pax)); idxs.append(len(var_idx) - 1)
    rows += [row] * len(idxs); cols += idxs; vals += [1.0] * len(idxs)
    lb.append(1.0); ub.append(1.0); row += 1
rows += [row] * len(var_idx); cols += list(range(len(var_idx))); vals += [float(v[2]) for v in var_idx]
lb.append(float(TOTAL)); ub.append(float(TOTAL)); row += 1
A = lil_matrix((row, len(costs)))
for i, j, v in zip(rows, cols, vals):
    A[i, j] = v
t0 = time.perf_counter()
res = milp(c=np.array(costs), constraints=LinearConstraint(A.tocsr(), lb, ub),
           integrality=np.ones(len(costs)), bounds=Bounds(0, 1),
           options={"time_limit": 120, "mip_rel_gap": 0.0})
t_hi = time.perf_counter() - t0
hi_trips = {}
for i in np.where(res.x > 0.5)[0]:
    ln, h, t = var_idx[i]; hi_trips[(ln, h)] = t
w, e = evaluate(hi_trips)
results["scipy-milp-higs"] = {"status": int(res.status), "s": round(t_hi, 2), "wait": round(w),
                              "excess": round(e), "score": round(w + PEN * e)}
print("SciPy/HiGHS:", results["scipy-milp-higs"])

# ---------- 3) Greedy marjinal (numpy, çözücü yok) ----------
g = {(c[0], c[1]): 1 for c in cells}
gain = []
for c in cells:
    ln, h, pax, b = c
    gain.append((score(1, pax) - score(2, pax), c))      # ilk ek seferin marjinal kazancı
t0 = time.perf_counter()
used = len(cells)
# her hücreye başlangıç 1 sefer ver; kalan bütçeyi en yüksek marjinal kazançlı hücreye ekle
heap = [(-(score(g[(c[0], c[1])], c[2]) - score(g[(c[0], c[1])] + 1, c[2])), c[0], c[1]) for c in cells]
import heapq
heapq.heapify(heap)
while used < TOTAL:
    neg, ln, h = heapq.heappop(heap)
    c = next(x for x in cells if x[0] == ln and x[1] == h)
    t = g[(ln, h)]
    if t >= max(c[3], 1) + 10:
        continue
    g[(ln, h)] = t + 1
    used += 1
    heapq.heappush(heap, (-(score(t + 1, c[2]) - score(t + 2, c[2])), ln, h))
t_gr = time.perf_counter() - t0
w, e = evaluate(g)
results["greedy"] = {"s": round(t_gr, 3), "wait": round(w), "excess": round(e), "score": round(w + PEN * e)}
print("Greedy:", results["greedy"])

# ---------- 4) SciPy SLSQP (sürekli gevşetme + yuvarlama) ----------
n = len(cells)
pax_v = np.array([c[2] for c in cells], float)
base_v = np.array([c[3] for c in cells], float)
hi_v = np.array([max(c[3], 1) + 10 for c in cells], float)
x0 = base_v.astype(float)

def obj(x):
    return float(np.sum(pax_v * 30.0 / np.maximum(x, 1e-6) + PEN * np.maximum(0, pax_v - x * CAP)))

t0 = time.perf_counter()
r = minimize(obj, x0, method="SLSQP", bounds=list(zip(np.ones(n), hi_v)),
             constraints=[{"type": "eq", "fun": lambda x: x.sum() - TOTAL}],
             options={"maxiter": 400, "ftol": 1e-9})
t_sl = time.perf_counter() - t0
xr = np.clip(np.round(r.x), 1, None)
# yuvarlama sonrası toplamı TOTAL'e sabitle (artış/azaliş greedy)
while xr.sum() > TOTAL:
    j = int(np.argmax(xr)); xr[j] -= 1
while xr.sum() < TOTAL:
    j = int(np.argmin(pax_v * 30.0 / xr)); xr[j] += 1
sl_trips = {cells[i][:2]: int(xr[i]) for i in range(n)}
w, e = evaluate(sl_trips)
results["scipy-slsqp"] = {"s": round(t_sl, 2), "wait": round(w), "excess": round(e), "score": round(w + PEN * e),
                          "converged": bool(r.success)}
print("SciPy/SLSQP (yuvarlanmış):", results["scipy-slsqp"])

results["baseline"] = {"wait": round(bw), "excess": round(be), "score": round(bw + PEN * be), "trips": TOTAL}
results["kapsam"] = {"hat": len(lines), "hat_saat": len(cells), "yolcu": round(DEMAND), "sefer": TOTAL}
for k, v in results.items():
    if isinstance(v, dict) and "wait" in v:
        v["bekleme_kazanc_yuzde"] = round(100 * (1 - v["wait"] / bw), 1)
(P / "results" / "solver_compare.json").write_text(json.dumps(results, ensure_ascii=False, indent=1))
print(json.dumps(results, ensure_ascii=False, indent=1))
