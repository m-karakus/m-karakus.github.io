#!/usr/bin/env python3
"""İETT RouteDetail'den hat sefer saatlerini çeker (iş günü / cumartesi / pazar).

Çıktı: results/iett_schedule.json  {hat: {"is_gunu": {"HH": n}, "saatler": {...}}}
"""
import html as _html, json, re, pathlib, time
import urllib.parse, urllib.request

P = pathlib.Path(__file__).parent
OUT = P / "results" / "iett_schedule.json"
OUT.parent.mkdir(exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 (archie research)"}
BASE = "https://iett.istanbul"


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read().decode("utf-8", "replace")


def post(url, data):
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(url, data=body, headers=UA)
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read().decode("utf-8", "replace")


HID = ["hatkod", "hatstart", "hatend", "languageid", "GetPlanlananSeferSaati",
       "GetMetobusFrekans", "SHATBASI", "SHATSONU"]


def hidden(html):
    out = {}
    for k in HID:
        m = re.search(rf'id="{k}"[^>]*value="([^"]*)"|value="([^"]*)"[^>]*id="{k}"', html)
        if m:
            v = m.group(1) if m.group(1) is not None else m.group(2)
            out[k] = _html.unescape(v)
        else:
            # value bir satır sonrası gelebilir
            m2 = re.search(rf'id="{k}"[^>]*>\s*<', html)
            out[k] = ""
    return out


def parse_tables(html):
    """(yön, [iş günü saatleri], [cumartesi], [pazar]) listesi döndürür."""
    tables = []
    for tbl in re.findall(r"<table class=\"line-table\">(.*?)</table>", html, re.S):
        head = re.search(r"<th[^>]*>(.*?)</th>", tbl, re.S)
        direction = re.sub(r"<[^>]+>", "", head.group(1)).strip() if head else ""
        rows = re.findall(r"<tr>(.*?)</tr>", tbl, re.S)
        wk, sat, sun = [], [], []
        for row in rows:
            tds = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
            if len(tds) != 3:
                continue
            cells = [re.sub(r"<[^>]+>", "", c).replace("&nbsp;", " ").strip() for c in tds]
            for lst, cell in zip((wk, sat, sun), cells):
                for t in re.findall(r"(\d{1,2}[:.]\d{2})", cell):
                    lst.append(t.replace(".", ":"))
        tables.append({"yon": direction, "is_gunu": wk, "cumartesi": sat, "pazar": sun})
    return tables


def hour_counts(times):
    h = {}
    for t in times:
        hh = t.split(":")[0].zfill(2)
        h[hh] = h.get(hh, 0) + 1
    return h


def fetch_line(code):
    html = get(f"{BASE}/RouteDetail?hkod={urllib.parse.quote(code)}")
    h = hidden(html)
    if not h.get("hatkod"):
        return None
    payload = {
        "hCode": h.get("hatkod", code),
        "rstart": h.get("hatstart", ""), "rend": h.get("hatend", ""),
        "timeschule": h.get("GetPlanlananSeferSaati", ""),
        "freq": h.get("GetMetobusFrekans", ""),
        "lngid": h.get("languageid", "1"),
    }
    sh = post(f"{BASE}/tr/RouteStation/GetScheduledDepartureTimes", payload)
    tables = parse_tables(sh)
    wk, sat, sun = [], [], []
    for t in tables:
        wk += t["is_gunu"]; sat += t["cumartesi"]; sun += t["pazar"]
    return {"kod": code, "yonler": [t["yon"] for t in tables],
            "is_gunu": hour_counts(wk), "cumartesi": hour_counts(sat), "pazar": hour_counts(sun),
            "sefer_sayisi": {"is_gunu": len(wk), "cumartesi": len(sat), "pazar": len(sun)},
            "ham_is_gunu": wk}


def main():
    codes = json.loads((P / "top_lines.json").read_text())
    data = json.loads(OUT.read_text()) if OUT.exists() else {}
    for i, code in enumerate(codes, 1):
        if code in data and data[code] and data[code].get("sefer_sayisi", {}).get("is_gunu", 0) > 0:
            continue
        try:
            r = fetch_line(code)
            data[code] = r
            n = r["sefer_sayisi"]["is_gunu"] if r else 0
            print(f"{i}/{len(codes)} {code}: {n} iş günü seferi", flush=True)
        except Exception as e:
            print(f"{i}/{len(codes)} {code}: HATA {e}", flush=True)
            data[code] = None
        time.sleep(1.5)
        OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1))
    print("bitti", len([v for v in data.values() if v]))


if __name__ == "__main__":
    main()
