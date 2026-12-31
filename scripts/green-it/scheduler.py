#!/usr/bin/env python3
"""Karbon-duyarlı zamanlayıcı: 24 saatlik tahminden en düşük karbonlu pencereyi seçer.

Kullanım: python3 scheduler.py --deadline-hours 12 --duration-min 30
Kaynak: National Grid ESO Carbon Intensity API (UK, açık, anahtarsız).
"""
import argparse, json, urllib.request
from datetime import datetime, timedelta, timezone

URL = "https://api.carbonintensity.org.uk/intensity"


def get_json(url):
    req = urllib.request.Request(url, headers={"Accept": "application/json",
                                               "User-Agent": "archie-blog/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def fetch_forecast(hours=24):
    now = datetime.now(timezone.utc)
    round_min = 30 if now.minute >= 30 else 0
    now = now.replace(minute=round_min, second=0, microsecond=0)
    end = now + timedelta(hours=hours)
    d = get_json(f"{URL}/{now:%Y-%m-%dT%H:%M}Z/{end:%Y-%m-%dT%H:%M}Z")
    return [{"from": s["from"], "to": s["to"],
             "g": s["intensity"].get("forecast"),
             "index": s["intensity"].get("index")} for s in d["data"]]


def pick(slots, deadline_hours, duration_min):
    now = datetime.now(timezone.utc)
    limit = now + timedelta(hours=deadline_hours)
    n = max(1, duration_min // 30)
    cands = []
    for i in range(0, max(0, len(slots) - n + 1)):
        window = slots[i:i + n]
        start = datetime.fromisoformat(window[0]["from"].replace("Z", "+00:00"))
        end = datetime.fromisoformat(window[-1]["to"].replace("Z", "+00:00"))
        if end > limit:
            break
        if start < now:
            continue
        gs = [w["g"] for w in window if w["g"] is not None]
        if len(gs) != n:
            continue
        cands.append({"start": start, "end": end, "mean_g": sum(gs) / n})
    if not cands:
        return None, None
    return min(cands, key=lambda c: c["mean_g"]), max(cands, key=lambda c: c["mean_g"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--deadline-hours", type=float, default=12)
    ap.add_argument("--duration-min", type=int, default=30)
    ap.add_argument("--save", default="scheduler_run.json")
    a = ap.parse_args()

    slots = fetch_forecast(24)
    tnow = datetime.now(timezone.utc)
    now_slot = next((s for s in slots if datetime.fromisoformat(s["from"].replace("Z", "+00:00")) <= tnow
                     < datetime.fromisoformat(s["to"].replace("Z", "+00:00"))), slots[0])
    best, worst = pick(slots, a.deadline_hours, a.duration_min)
    print(f"Şimdi: {now_slot['from']} → {now_slot['g']} gCO2/kWh")
    print(f"Tahmin: {len(slots)} slot, {slots[0]['from']} → {slots[-1]['to']}")
    if best is None:
        print("Pencere içinde uygun slot yok"); return
    print(f"SEÇİLDİ: {best['start']:%m-%d %H:%M}Z → {best['end']:%H:%M}Z "
          f"(ort {best['mean_g']:.1f} gCO2/kWh)")
    print(f"Kaçırılan en kötü: {worst['start']:%m-%d %H:%M}Z "
          f"(ort {worst['mean_g']:.1f}) — {worst['mean_g']/best['mean_g']:.2f}×")
    print(f"Erteleme: {(best['start'] - datetime.now(timezone.utc)).total_seconds()/3600:.1f} saat")
    json.dump({"run_at": datetime.now(timezone.utc).isoformat(), "deadline_hours": a.deadline_hours,
               "now": now_slot, "best": {**best, "start": best["start"].isoformat(),
                                          "end": best["end"].isoformat()},
               "worst": {**worst, "start": worst["start"].isoformat(),
                         "end": worst["end"].isoformat()},
               "slots": slots}, open(a.save, "w"), indent=2)


if __name__ == "__main__":
    main()
