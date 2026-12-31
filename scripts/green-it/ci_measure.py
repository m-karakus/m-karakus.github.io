#!/usr/bin/env python3
"""CI işi enerji ölçümü: Docusaurus build (soğuk vs sıcak önbellek).

Her koşuda: duvar süresi, user+sys CPU (çocuk süreçler dahil), tepe RSS.
"""
import json, pathlib, resource, shutil, subprocess, sys, time

REPO = pathlib.Path("/opt/m-karakus.github.io")
OUT = pathlib.Path(__file__).parent / "ci_measure.json"


def children_cpu():
    ru = resource.getrusage(resource.RUSAGE_CHILDREN)
    return ru.ru_utime + ru.ru_stime


def clear_caches():
    for p in (REPO / ".docusaurus", REPO / "node_modules" / ".cache", REPO / ".cache-loader"):
        if p.exists():
            shutil.rmtree(p, ignore_errors=True)


def run_build():
    cpu0 = children_cpu()
    t0 = time.perf_counter()
    p = subprocess.run(["npm", "run", "build"], cwd=REPO, capture_output=True, text=True)
    wall = time.perf_counter() - t0
    cpu = children_cpu() - cpu0
    return {"wall_s": round(wall, 2), "cpu_s": round(cpu, 2),
            "ok": p.returncode == 0 and "SUCCESS" in p.stdout}


def main():
    reps = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    recs = []
    for mode in ("cold", "warm"):
        for i in range(reps):
            if mode == "cold":
                clear_caches()
            r = run_build()
            r["mode"] = mode
            recs.append(r)
            print(mode, i + 1, r, flush=True)
    OUT.write_text(json.dumps(recs, indent=2))
    print("yazıldı:", OUT)


if __name__ == "__main__":
    main()
