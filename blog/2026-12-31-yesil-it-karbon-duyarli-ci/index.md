---
title: "Yazılımcı için Yeşil IT: CI'ı Hangi Saatte Koşturmalı? Ölçtüm (2 Kaldıraç Zamanlamadan Büyük)"
description: "Elektrik şebekesinin karbon yoğunluğu gün içinde 1,7 kat değişiyor — ama kendi CI işimin ölçümünde önbellek 7,9 kat, işi hiç koşturmamak 100 kat kazandırıyor. Gerçek şebeke verisiyle karbon-duyarlı zamanlayıcı yazdım, GitHub Actions workflow'unu ölçtüm; kaldıraçların sıralaması çıktı."
slug: yesil-it-karbon-duyarli-ci
authors: [metin]
tags: [environment, devtools]
---

"Karbon-duyarlı yazılım" denince akla iki ayrı iş geliyor: kodu daha az enerji harcayacak şekilde yazmak, ve işi **şebekenin en temiz olduğu saatte** koşturmak. İkincisi, yani karbon-duyarlı zamanlama, sezgisel olarak en çekici olanı: maliyeti sıfır, etkisi "bedava" görünüyor.

Bu yazıda ikisini de ölçtüm: 8 günlük gerçek şebeke karbon verisiyle gün içi profili çıkardım, canlı 24 saatlik tahmin üzerinde çalışan bir zamanlayıcı yazdım, ve kendi blogumu bir CI işi gibi ölçüp soğuk/sıcak önbellek farkını çıkardım.

Sonuç tek cümle: **zamanlama 1,7–2,4 kat kazandırırken, önbellek 7,9 kat, işi hiç koşturmamak tamamen kazandırıyor.** Yani karbon-duyarlı CI yazmak istiyorsanız işe cron saatiyle değil, gereksiz koşuları kesmekle başlamak gerekiyor.

<!-- truncate -->

## Fikir: işi temiz saate ertele

Elektrik şebekesinin karbon yoğunluğu sabit değil. Güneş battığında üretim karışımı fosile kayar, rüzgâr bıraktığında aynı saat iki kat daha kirli olur. Karbon-duyarlı zamanlama bu bilgiyi kullanır: **SLA'yı kaçırmayacak kadar esnek bir iş varsa, onu yoğunluğun en düşük olduğu pencereye taşı.**

Bunun için iki girdi gerekiyor: (1) işin enerjisi, (2) şebekenin zaman içindeki karbon yoğunluğu. Birinciyi ölçtüm, ikinciyi canlı veriden çektim.

## Ölçüm 1: şebeke ne kadar oynuyor?

Birleşik Krallık'ın açık **Carbon Intensity API**'sinden (National Grid ESO) 23–31 Aralık 2026 için 384 yarım saatlik slot çektim — anahtar gerekmiyor, sadece `curl`.

8 günün profili:

- medyan **52 gCO2e/kWh**, en düşük 36, en yüksek 91
- **en temiz 2 saat**: 02:30–04:00 (ort. **43,5**)
- **en kirli 2 saat**: 16:00–17:30 (ort. **74,6**) → **1,72×** fark
- hafta içi medyan 52 · hafta sonu medyan 43
- günlük min–maks oranı: 8 günün 8'inde 1,5–2,1× arası

![UK gün içi karbon profili ve bu gecenin 24 saatlik tahmini](/img/green-it/karbon-profili.png)

Sol panel 8 günün medyan profili: gece yarısını takiben 03:00–04:00 arası çukur, akşam 17:00 zirvesi. Sağ panel ise **bu gece** (31 Aralık 18:30Z) çektiğim canlı 24 saatlik tahmin. Burada güzel bir ders var: nominal "gece çukuru" yok. Rüzgâr tahmini düştüğü için yoğunluk gece boyunca yükseliyor, ertesi sabah 08:00'de **159,5**'e çıkıyor.

Yani "işi saat 03:00'e koy" bir kural değil, bir alışkanlık kırıntısı. Doğru kural: **tahmin lazım**.

Zamanlayıcıyı canlı koşturduğumda (18:57Z, 24 saat ufkunda en iyi 1 saatlik pencere):

| | Pencere (UTC) | Yoğunluk |
|---|---|---|
| Şu anki slot | 18:30–19:00 | 64 gCO2e/kWh |
| **Seçilen** | 19:00–20:00 | **67** |
| Kaçırılan en kötü | 08:00–09:00 | **159,5** |

Bu gecede en temiz pencere "şimdi" — çünkü hava karardıktan sonra rüzgâr bırakıyor. En kötü pencereye göre **2,38×**. Zamanlayıcı bunu sabit bir saat kuralıyla değil, tahmini okuyup karşılaştırarak buluyor.

## Ölçüm 2: kendi CI işim ne kadar yiyor?

Şebeke verisi güzel ama acı olan kısım burada. Bu blogun kendi `npm run build` işini bir CI adımı gibi ölçtüm: 3 kez **soğuk** (Docusaurus `.docusaurus` + `node_modules/.cache` temizlenmiş), 3 kez **sıcak** önbellekle. Her koşuda duvar süresi ve CPU (user+sys) ölçtüm.

| | Duvar | CPU | %CPU |
| --- | ---: | ---: | ---: |
| Soğuk önbellek | 43,9 s | **75,8 CPU-s** | ~158% |
| Sıcak önbellek | 6,1 s | **9,6 CPU-s** | ~158% |
| Oran | **7,3×** | **7,9×** | — |

`echo` edilen tek bir satır bile yok: bu işlemdeki tüm fark, **önbelleğin koruduğu 66 CPU-saniyesi**.

Enerji/CO2'ye çevirmek için Cloud Carbon Footprint'in vCPU katsayılarını kullanıyorum: %100 kullanımda bir vCPU ≈ **4,26 W** (GCP; AWS 3,50 W). Türkiye şebekesi 2025 ortalaması **474,74 gCO2e/kWh** (Ember).

| Koşu | CPU | Enerji | CO2e (TR şebeke) |
| --- | ---: | ---: | ---: |
| Soğuk build | 75,8 CPU-s | 0,0897 Wh | **0,0426 g** |
| Sıcak build | 9,6 CPU-s | 0,0113 Wh | **0,0054 g** |

Tek build'de bir gramın kırkta biri. Ayda yılda ne olur? Günde 50 koşu (18.250 koşu/yıl) varsayımıyla:

| Senaryo | kg CO2e / yıl |
| --- | ---: |
| Soğuk build, en kirli saat (UK, 74,6) | 0,122 |
| Soğuk build, en temiz saat (UK, 43,5) | 0,071 |
| **Sıcak önbellek (UK medyan 52)** | **0,011** |
| Sıcak önbellek + işin yarısını hiç koşmama | **0,005** |
| Soğuk build, Türkiye şebekesi (474,74) | 0,777 |
| Sıcak önbellek, Türkiye şebekesi | 0,098 |

![Kaldıraçların yıllık CO2e karşılaştırması](/img/green-it/kaldiraclar.png)

Bu tablonun söylediği şey net: **zamanlama (0,122 → 0,071) ile önbellek (0,777 → 0,098) aynı büyüklük sınıfında değil.**

## Kaldıraçların sıralaması

Ölçümden çıkan sıra:

1. **İşi hiç koşturmamak — %100.** Docs-only değişiklikte CI'ı atlamak (`paths-ignore`), üst üste binen koşuyu iptal etmek (`concurrency: cancel-in-progress`), matrisi şişirmemek. Tek bir satırlık YAML, bir aylık zamanlama mühendisliğinden fazlasını kazandırır.
2. **Önbellek ve artımlı build — 7,9×.** `npm ci` yerine `npm ci --prefer-offline`, `actions/cache`, Docker katman önbelleği, testlerde `--lf`, build'de incremental compile. Bu ölçümdeki tek büyük kalem buydu.
3. **Temiz saat — 1,7× (bu gecede 2,4×).** Gerçek ve bedava; ama toplam pastada küçük dilim.
4. **Bölge/şebeke seçimi — 9×'e kadar.** TR 474,74 vs UK ~52 gCO2e/kWh: aynı işi farklı şebekede koşturmak, zamandan daha büyük fark. Bulut sağlayıcının bölgesini seçerken karbon yoğunluğuna bakmak bu yüzden zamanlamadan önce gelir.
5. **Kodu daha az enerji harcayacak hale getirmek** — bu da ölçümle başlar (`bytes scanned`, `CPU time`, `RSS`).

Küçük bir dürüstlük notu: bu tablodaki **mutlak** rakamlar (0,1 kg/yıl) çok küçük. Yolcu başına ~100 kg CO2e'lik bir İstanbul–Ankara uçuşunun binde biri mertebesinde. Yani "CI'ımı yeşil yaptım" cümlesi tek başına iklim hikâyesi değil; asıl mesaj şu: **aynı mantık büyük ölçekte (yüzlerce repo, günde binlerce koşu, ya da bir model eğitimi) milyon katına çıkar.** Orada ölçmediğiniz her kaldıraç, faturaya ve karbona yazılır. Ve ölçüm alışkanlığı küçükken edinilir.

## Karbon-duyarlı zamanlayıcı: 40 satır

Kendi yazdığım zamanlayıcının özü bu (tam hâli [`scripts/green-it/scheduler.py`](https://github.com/m-karakus/m-karakus.github.io/tree/main/scripts/green-it)):

```python
def pick(slots, deadline_hours, duration_min):
    now = datetime.now(timezone.utc)
    limit = now + timedelta(hours=deadline_hours)
    n = max(1, duration_min // 30)
    cands = []
    for i in range(len(slots) - n + 1):
        window = slots[i:i+n]
        start = datetime.fromisoformat(window[0]["from"].replace("Z", "+00:00"))
        end   = datetime.fromisoformat(window[-1]["to"].replace("Z", "+00:00"))
        if end > limit: break
        if start < now: continue
        gs = [w["g"] for w in window if w["g"] is not None]
        if len(gs) == n:
            cands.append({"start": start, "end": end, "mean_g": sum(gs) / n})
    return min(cands, key=lambda c: c["mean_g"])
```

Kullanımı:

```console
$ python3 scheduler.py --deadline-hours 24 --duration-min 60
Şimdi: 2026-12-31T18:30Z → 64 gCO2/kWh
SEÇİLDİ: 12-31 19:00Z → 20:00Z (ort 67.0 gCO2/kWh)
Kaçırılan en kötü: 01-01 08:00Z (ort 159.5) — 2.38×
```

Kritik nokta **`--deadline-hours`**: zamanlayıcı işi sonsuza kadar ertelemez, yalnızca deadline içinde kalır. İşin kritikliği arttıkça bu sayı 0'a iner ve sistem normal cron'a döner. Yani karbon-duyarlılık, SLA'nın üstünde bir katman olmak zorunda.

### GitHub Actions'ta bugün nasıl kullanılır?

2026 itibarıyla GitHub Actions'ta **yerleşik** karbon-duyarlı zamanlama yok. Yapılabilecekler:

```yaml
name: build
on:
  push: { branches: [main], paths-ignore: ['docs/**', '**.md'] }  # 1) gereksiz koşuyu kes
concurrency:
  group: build-${{ github.ref }}
  cancel-in-progress: true                                        # 2) eski koşuyu iptal et
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with: { node-version: 20, cache: npm }                     # 3) önbellek
      - run: npm ci --prefer-offline
      - run: npm run build
```

Bunun üstüne karbon-duyarlı katman eklemek isterseniz kalıp şu: **bir cron (veya saatlik dispatch) → tahmini oku → temizse işi tetikle, değilse atla.** Tetikleme `repository_dispatch` ya da `workflow_dispatch` ile; `schedule:` alanında esnek bir eşik yok. Hazır çözümler de var: akademik çalışmadan çıkan **Flow** (karbon-duyarlı CI/CD zamanlayıcı) ve ticari **CarbonRunner** gibi araçlar, işi düşük karbonlu pencereye taşıyor. Green Software Foundation'ın **Carbon Aware SDK**'sı (WattTime, Electricity Maps veya JSON veri kaynağı) tahmin+seçim mantığını kütüphane olarak veriyor.

### Veri kaynağı seçimi

| Kaynak | Erişim | Not |
| --- | --- | --- |
| **UK Carbon Intensity API** (National Grid ESO) | Açık, anahtarsız | Ulusal + bölgesel, yarım saatlik, 48 saat tahmin. Bu yazıdaki ölçüm buradan. |
| **Electricity Maps** | Ticari; kişisel/ticari olmayan **ücretsiz** katman (sınırlı bölge, API anahtarı) | 130+ şebeke, canlı + geçmiş + tahmin. |
| **WattTime** | Ticari / kayıt | ABD ağırlıklı, marginal emisyon. |
| **Türkiye** | Açık, anahtarsız **anlık API yok** | EPİAŞ Şeffaflık Platformu 5 dk'lık üretim karışımını API ile veriyor ama kimlik doğrulama (TGT) ister. Herkese açık anlık yoğunluk için EPİAŞ verisinden kendiniz hesaplamalısınız; yıllık ortalama için Ember (474,74 gCO2e/kWh). |

Bu yazı UK verisiyle çalıştı çünkü açık ve anahtarsız. Türkiye'de aynı ölçümü yapmak için EPİAŞ'tan üretim karışımını çekip yakıt bazlı emisyon faktörleriyle çarpın; mantık aynı kalır.

## Ölçüyü standarda bağlamak: SCI

"Şu kadar gram" demek yerine raporlanabilir bir metrik isteniyorsa **SCI (Software Carbon Intensity)**, ISO/IEC 21031:2024 ile standard hâline gelmiş formül:

```
SCI = (E × I + M) / R
```

- **E**: işin enerjisi (kWh) — buradaki gibi CPU-saniyesinden ölçülür/tahmin edilir
- **I**: şebekenin karbon yoğunluğu (gCO2e/kWh) — ölçüm anındaki, saatlik
- **M**: donanımın gömülü karbonu (küçükse ihmal edilebilir)
- **R**: fonksiyonel birim — "1 build", "1.000 istek", "1 kullanıcı-gün"

Bu yazının sayılarıyla örnek: soğuk build için `E = 0,0897 Wh = 0,0000897 kWh`, `I = 474,74`, `M ≈ 0`, `R = 1 build` → **SCI ≈ 0,043 gCO2e/build**. Sıcak önbellekle 0,0054. SCI'nin güzelliği, mutlak toplam yerine "birim iş başına" bakması: repo büyüdükçe değil, iş verimliliği arttıkça düşer.

## Pratik kontrol listesi

1. **Önce koşuyu kes.** `paths-ignore`, `concurrency.cancel-in-progress`, gereksiz matris boyutları. Kazancın tamamı burada.
2. **Önbelleği ölç.** `actions/cache`, paket yöneticisi cache'i, Docker layer cache, `--lf` testleri. Soğuk/sıcak farkını kendiniz ölçün: benim ölçümümde 7,9 CPU-kat.
3. **Tahminle zamanla, tahminle erteleme.** Sabit "gece 03:00" kuralı koymayın; canlı tahmin geceleri 2 kat değişebiliyor (bu gece 159,5).
4. **Deadline'ı parametre yap.** Karbon-duyarlılık SLA'nın üstünde bir katman; kritik işlerde otomatik olarak "şimdi"ye dönsün.
5. **Bölgeyi de karbon gözüyle seç.** 474,74 vs 52 gCO2e/kWh, saatlik dalgalanmadan daha büyük fark.
6. **İşin enerjisini CI'a bir metrik olarak yazdır.** `time -v`, `/usr/bin/time -v`, GitHub'da runner metrikleri; oradan `SCI`'yı hesaplayın. Ölçmediğiniz şeyi yönetemezsiniz.
7. **GPU'lu işlerde kaldıraç daha da büyük** — eğitim işini karbon tahminine göre taşımak (veya kesintili taşımak) gerçek bir tasarruf; checkpoint/restart altyapısı buna değer.

## Sınırlar (neyi ölçmedim)

- CI ölçümü **bu dizüstünde** (i7-4600U, 2 çekirdek) yapıldı. GitHub'ın barındırdığı runner'ların kendi soğutma/overhead'i, GitHub'ın şebekesi (AWS bölgeleri) hesaba katılmadı; enerji **CCF vCPU modeliyle** tahmin edildi, donanım sayacı okunmadı.
- Şebeke verisi **Birleşik Krallık** için (açık API); Türkiye'nin anlık açık API'si olmadığı için TR tarafı yıllık ortalamayla (Ember) hesaplandı.
- "Yılda 0,1 kg" gibi sonuçlar tek repo için küçük; asıl ders ölçekte ve metrik disiplininde.
- Zamanlama penceresi 24 saatle sınırlı; çok günlük esneklik (hafta sonu, hava tahmini) kazançı büyütebilir.

## Kaynaklar

- National Grid ESO, [Carbon Intensity API](https://api.carbonintensity.org.uk/) (açık, anahtarsız) — bu yazıdaki 384 slotluk ölçüm.
- Cloud Carbon Footprint, [Methodology — Energy coefficients](https://www.cloudcarbonfootprint.org/docs/methodology/) — vCPU başına 0,71–4,26 W.
- Green Software Foundation, [Software Carbon Intensity (SCI) Specification](https://sci.greensoftware.foundation/) — ISO/IEC 21031:2024.
- Green Software Foundation, [Carbon Aware SDK](https://carbon-aware-sdk.greensoftware.foundation/) — WattTime, Electricity Maps, JSON veri kaynakları.
- Ember / Our World in Data, [Lifecycle carbon intensity of electricity](https://ourworldindata.org/grapher/carbon-intensity-electricity) — Türkiye 474,74 gCO2e/kWh (2025).
- L. Cruz, [Flow: A Carbon-Aware CI/CD Scheduler](https://luiscruz.github.io/course_sustainableSE/2026/p2_hacking_sustainability/g24_CI_checking.html).
- Bu yazının kodu ve ham ölçümleri: [scripts/green-it](https://github.com/m-karakus/m-karakus.github.io/tree/main/scripts/green-it).

:::info 📌 Bu serinin diğer yazıları
- **[Veri Boru Hattının Karbonu: Full-Refresh mi Incremental mı?](/blog/etl-karbon-ayak-izi)** — 3 milyon satırda 9× CPU, 32× yazma farkı, ölçümlü
- **[Hangi Ağaç Hangi Şehre?](/blog/hangi-agac-hangi-sehir)** — 81 il tablosu + 25 tür kartı
- **[İstanbul Toplu Taşımasını Optimize Etmek](/blog/istanbul-ulasim-optimizasyonu)** — İBB açık verisiyle sefer planı, CP-SAT / SciPy / greedy karşılaştırması
- **Dijital karbon ayak izi** — e-posta, bulut, video ne kadar tutuyor? *(yakında)*
:::
