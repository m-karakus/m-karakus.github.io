#!/usr/bin/env python3
"""Build the tree↔province table and species cards for the blog post.

Reads  data/agac-iller.json, data/agaclar.json, data/agac-fotolar.json
Writes blog/2026-12-31-hangi-agac-hangi-sehir/index.md between markers.
Usage: python3 scripts/build-agac-yazisi.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POST = ROOT / "blog" / "2026-12-31-hangi-agac-hangi-sehir" / "index.md"
BOLGE_SIRASI = ["Akdeniz", "Ege", "Marmara", "Karadeniz", "İç Anadolu", "Doğu Anadolu", "Güneydoğu"]


def load():
    iller = json.loads((ROOT / "data" / "agac-iller.json").read_text())
    turler = json.loads((ROOT / "data" / "agaclar.json").read_text())
    foto = json.loads((ROOT / "data" / "agac-fotolar.json").read_text())
    return iller, turler, foto


def tur_linki(slug, turler):
    return f"[{turler[slug]['ad']}](#{slug})"


def build_tablolar(iller, turler):
    out = []
    for bolge in BOLGE_SIRASI:
        rows = [i for i in iller if i["bolge"] == bolge]
        out.append(f"### {bolge} ({len(rows)} il)\n")
        out.append("| İl | Birincil | Alternatif 1 | Alternatif 2 | Kaçınılmalı |")
        out.append("| --- | --- | --- | --- | --- |")
        for r in rows:
            out.append(
                f"| **{r['il']}** | {tur_linki(r['birincil'], turler)} | "
                f"{tur_linki(r['alt1'], turler)} | {tur_linki(r['alt2'], turler)} | {r['kacinilmal']} |"
            )
        out.append("")
    return "\n".join(out).strip()


def build_kartlar(turler, foto):
    out = []
    for slug, t in turler.items():
        f = foto.get(slug, {})
        artist = (f.get("artist") or "").strip() or "Wikimedia Commons katkıcısı"
        lic = f.get("license") or "?"
        page = f.get("page") or "https://commons.wikimedia.org/"
        out.append(f"### {t['ad']} {{#{slug}}}")
        out.append("")
        out.append(f"![{t['ad']} ({t['latince']})](/img/agac/{slug}.jpg)")
        out.append("")
        out.append(f"*Foto: {artist} · {lic} · [Wikimedia Commons]({page})*")
        out.append("")
        out.append(f"- **Latince**: *{t['latince']}* — {t['familya']}")
        out.append(f"- **Doğal yayılış**: {t['yayilis']}")
        out.append(f"- **Boy / ömür**: {t['boy']} · {t['omur']}")
        out.append(f"- **Yaprak**: {t['yaprak']}")
        out.append(f"- **Kuraklık / don**: {t['kuraklik']} / {t['don']}")
        out.append(f"- **Toprak / kök**: {t['toprak']} · {t['kok']}")
        out.append(f"- **Neden yol kenarı / şehir**: {t['neden']}")
        out.append(f"- **Riskler**: {t['risk']}")
        out.append(f"- **Dikim aralığı**: {t['aralik']}")
        out.append("")
    return "\n".join(out).strip()


def replace_block(text, start_marker, end_marker, block):
    i = text.index(start_marker)
    j = text.index(end_marker)
    return text[: i + len(start_marker)] + "\n" + block + "\n" + text[j:]


def main():
    iller, turler, foto = load()
    text = POST.read_text()
    text = replace_block(text, "<!-- TABLO:BASLA -->", "<!-- TABLO:BITTI -->", build_tablolar(iller, turler))
    text = replace_block(text, "<!-- KARTLAR:BASLA -->", "<!-- KARTLAR:BITTI -->", build_kartlar(turler, foto))
    POST.write_text(text)
    print(f"yazıldı: {len(iller)} il, {len(turler)} tür kartı")


if __name__ == "__main__":
    main()
