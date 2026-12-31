# Yeşil IT ölçüm labı — karbon-duyarlı CI ve zamanlama

Blog yazısı [Yazılımcı için Yeşil IT](/blog/yesil-it-karbon-duyarli-ci) için kullanılan
kod ve ham çıktılar.

## Dosyalar

| Dosya | Ne yapar |
| --- | --- |
| `analyze.py` | 8 günlük UK karbon yoğunluğu verisinden gün içi profili, en iyi/en kötü 2 saatlik pencereyi ve hafta içi/sonu farkını çıkarır. |
| `scheduler.py` | Canlı 24 saatlik tahmini çeker, `--deadline-hours` içinde en düşük karbonlu pencereyi seçer. |
| `ci_measure.py` | Docusaurus build'i soğuk/sıcak önbellekle koşar, duvar süresi + CPU (user+sys) ölçer. |
| `compute.py` | Ölçümleri enerji/CO2e'ye çevirir, yıllık senaryoları üretir (`results/summary.json`). |
| `make_charts.py` | `static/img/green-it/*.png` grafiklerini üretir. |
| `results/uk_analysis.json` | 8 günlük profil, pencere özetleri. |
| `results/scheduler_24h.json` | Canlı zamanlayıcı koşusu + 49 slot tahmin. |
| `results/ci_measure.json` | 3 soğuk + 3 sıcak build ölçümü. |

## Çalıştırma

```bash
# 1) UK karbon verisi (anahtar gerekmez)
curl -s "https://api.carbonintensity.org.uk/intensity/2026-12-24T00:00Z/2026-12-31T23:30Z" \
  -o results/raw_week.json
python3 analyze.py           # raw_week.json'dan uk_analysis.json

# 2) Canlı zamanlayıcı (24 saat ufku, 60 dk)
python3 scheduler.py --deadline-hours 24 --duration-min 60 --save results/scheduler_24h.json

# 3) CI işi ölçümü (3 soğuk + 3 sıcak build)
python3 ci_measure.py 3

# 4) Enerji/CO2 + grafikler
python3 compute.py
python3 make_charts.py
```

## Model ve varsayımlar

- Enerji: CPU-saniyesi × **4,26 W/vCPU** (Cloud Carbon Footprint GCP katsayısı, %100 kullanım;
  AWS için 3,50 W). RAM, disk, ağ ve soğutma/overhead dışarıda.
- Şebeke: Türkiye 474,74 gCO2e/kWh (Ember, 2025); UK değerleri ölçümden (günlük medyan 52).
- Yıllık senaryo: günde 50 koşu × 365 gün = 18.250 koşu.
- Ölçüm ortamı: Intel i7-4600U (2 çekirdek/4 iş parçacığı), 7 GB RAM, Linux 6.8; boşta bekleyen
  sistem yükü ölçümler arasında sabit kabul edildi.
