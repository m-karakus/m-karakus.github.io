---
title: "Veri Boru Hattının Karbonu: Full-Refresh mı Incremental mı? 3 Milyon Satırda Ölçtüm"
description: "Full-refresh ile incremental ETL arasındaki CPU, süre, okuma-yazma ve CO2 farkını aynı veri ve dönüşümle ölçtüm: SQLite ve DuckDB'de 10'ar koşu, eşdeğerlik kontrollü. Sonuç: fark CPU'da 9 kat, yazmada 32 kat — karbon tarafında ise tablo ölçeğinde şaşırtıcı derecede küçük."
slug: etl-karbon-ayak-izi
authors: [metin]
tags: [environment, data-engineering]
---

“Full-refresh mı çeksem, incremental mı?” Bu soru genelde geliştirme süresi, maliyet ve SLA üzerinden tartışılır. Karbon tarafında ise hep bir his vardır: *incremental daha az enerji harcar, dolayısıyla daha az karbon.* Peki **ne kadar**?

Tahmin etmek yerine ölçtüm. Aynı tabloyu, aynı dönüşümle, iki yöntemle günlük yükledim; CPU süresi, duvar süresi, okunan/yazılan bayt ve bu CPU süresinin karbon karşılığını hesapladım. İki farklı motorla (satır depoları SQLite ve kolonar DuckDB), her biri 10'ar koşu.

Sonucu tek cümlede: **incremental CPU'da ~9×, yazmada ~32× daha ucuz — ama tek tablo ölçeğinde karbon farkı yuvarlanacak kadar küçük.** Yazının asıl kıymeti bu iki ifadenin arasındaki boşlukta: karbon nerede gerçekten birikiyor, nerede sadece hikaye?

<!-- truncate -->

## Neden bu yazı

Veri platformları sürekli "daha fazla veri, daha sık tazeleme" yönünde büyüyor. Bir yanda gece bir kez çalışan bir yükleme, diğer yanda saatlik (hatta 15 dakikalık) incremental işler. Her iki seçimin de bir enerji faturası var; ama bu faturayı **ölçmenin** alışkanlık olmadığını görüyorum. "İncremental yapalım, daha iyi" denir, sonra:

- pencere genişletilir (geç gelen veri yüzünden), iş yine tam taramaya döner,
- satır deposunda PK üzerinden upsert yeterince hızlı olmaz, küme büyütülür,
- ya da tam tersi: 200 satırlık bir boyut tablosu için incremental mimarisi kurulur.

Bu yüzden soruyu ölçülebilir hale getirdim: aynı dönüşüm, aynı veri, iki yöntem.

## Ölçüm düzeneği

Tekrar üretilebilir olsun diye kodun tamamı ve ham sonuçlar repoda: [`scripts/etl-energy/`](https://github.com/m-karakus/m-karakus.github.io/tree/main/scripts/etl-energy).

- **Kaynak**: `stg_orders` — 3.000.000 satır, 100 güne yayılı (her gün %1 yeni kayıt). Ayrıca "geç gelen güncellemeler": eski kayıtların %0,3'ü 1–2 gün sonra tekrar yazılıyor.
- **Dönüşüm** (iki modda birebir aynı): `ROUND(amount * 1.06, 2)` ve `UPPER(status)`.
- **Hedef**: `fact_orders`, birincil anahtar `id`.
  - **full-refresh**: hedefi baştan yaratır, kaynağın ilgili güne kadarki tüm satırlarını yeniden yazar.
  - **incremental**: son 3 günün değişenlerini okur, `INSERT … ON CONFLICT(id) DO UPDATE` ile birleştirir (`excluded.updated_at > hedef.updated_at` koşuluyla).
- **Doğrulama**: her koşudan sonra iki hedefin `COUNT(*)` ve `SUM(amount_try)` değeri karşılaştırılıyor — yalnızca **eşdeğerse** ölçüm geçerli (10/10 koşuda eşdeğer çıktı).
- **Ölçüm**: her koşu ayrı süreçte; duvar süresi `perf_counter`, CPU `getrusage` (user+sys), baytlar `/proc/self/io`. Özet **10 koşunun medyanı**.
- **Ortam**: Intel Core i7-4600U (2 çekirdek / 4 iş parçacığı), 7 GB RAM, Linux 6.8, Python 3.14, SQLite 3.53, DuckDB 2.0.1.
- **İkinci motor**: DuckDB — kaynak Parquet (ZSTD), 4 iş parçacığı, kolonar.

## 3 milyon satır: sonuçlar

### SQLite (satır deposu)

| Ölçüm | Full-refresh | Incremental | Oran |
| --- | ---: | ---: | ---: |
| İşlenen satır | 1.695.000 | 30.000 | 56× |
| CPU süresi | 1,935 s | 0,212 s | **9,1×** |
| Duvar süresi | 2,397 s | 0,235 s | 10,2× |
| Yazılan veri | 237,5 MB | 7,3 MB | **32×** |
| Okunan veri | 444,8 MB | 115,2 MB | 3,9× |

### DuckDB (kolonar)

| Ölçüm | Full-refresh | Incremental | Oran |
| --- | ---: | ---: | ---: |
| CPU süresi | 1,603 s | 0,334 s | 4,8× |
| Duvar süresi | 0,546 s | 0,212 s | 2,6× |
| Yazılan veri | 13,0 MB | 4,1 MB | 3,2× |
| Okunan veri | 16,2 MB | 4,2 MB | 3,8× |

![SQLite CPU ölçeği ve 3M satırdaki oranlar](/img/etl-energy/etl-enerji-olcum.png)

Bu tablolarda çıkan üç ayrıntı, tekrar yazacağım üç dersi de veriyor:

1. **Okuma tarafı beklediğiniz kadar düşmüyor.** Satır deposunda incremental 30.000 satır işlemesine rağmen 115 MB okudu — çünkü her upsert PK indeksinde sayfa araması yapıyor. Kolonar tarafta bu 4 MB'a iniyor (parquet'te sütun + bölge bazlı min/max ile budama).
2. **Kolonar motorda full-refresh "ucuz" görünüyor** (duvar süresi yalnızca 2,6× pahalı): 4 iş parçacığı paralel tarıyor, sıkıştırılmış parquet'i okuyor. Yani "incremental her yerde 10× kazandırır" doğru değil; motor mimarisi kazancı yer.
3. **Yazma farkı (32×) CPU farkından (9×) daha büyük.** Fiziksel yazma, kolonar depoda manifest/parquet yeniden yazımı, satır deposunda sayfa + WAL demek. Depolama/IO maliyeti ve yedek/snapshot tarafında bu doğrudan görünür.

## Ölçek: 300 bin → 10 milyon satır

| Kaynak satır | Full CPU | Incr CPU | Oran | Full yazma | Incr yazma |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 300.000 | 0,190 s | 0,020 s | 9,5× | 22,3 MB | 0,5 MB |
| 1.000.000 | 0,577 s | 0,059 s | 9,8× | 74,2 MB | 1,6 MB |
| 3.000.000 | 1,935 s | 0,212 s | 9,1× | 237,5 MB | 7,3 MB |
| 10.000.000 | 6,269 s | 1,471 s | **4,3×** | 749,2 MB | 189,1 MB |

Küçük ve orta tabloda kazanç sabit (~9×). 10 milyon satırda kazanç yarıya iniyor. Sebebi net: incremental'ın **okuma** maliyeti 2.066 MB'a çıkıp full-refresh'in tam taramasını (1.446 MB) geçiyor — PK üzerinden rastgele sayfa erişimi, sıralı okumadan pahalı.

Yani satır deposunda incremental bir noktadan sonra "daha az veri işliyorum" argümanıyla kendini savunamaz; **partition pruning + kolonar format** (veya dağıtık motorda partisyon kolonuyla `MERGE`) olmadan büyük tabloda avantaj eriyor.

## Pencere genişliği: geç gelen veri ne kadara patlıyor?

Geç gelen (late-arriving) güncellemeler yüzünden pencerenin kaç gün olacağı pratikte sık sorulur. Ölçüm, 3 milyon satırda:

| Pencere | Incr CPU | Full CPU | Oran |
| ---: | ---: | ---: | ---: |
| 1 gün | 0,117 s | 1,839 s | 15,7× |
| 3 gün | 0,212 s | 1,935 s | 9,1× |
| 7 gün | 0,407 s | 1,835 s | 4,5× |
| 14 gün | 0,782 s | 1,866 s | 2,4× |
| 30 gün | 1,468 s | 1,933 s | **1,3×** |

Dikkat: işlenen satır sayısı tüm pencerelerde aynı kaldı (30.000) — çünkü geç güncellemeler yalnızca 1–2 gün sonra geliyor. Maliyet, **pencerenin kendisini taramaktan** büyüyor (35 kat fark). 30 günlük bir pencere, "incremental" işi fiilen full-refresh'in %77'sine eşitliyor.

Üç ders: pencereyi kanıtla değil, ölçümle belirle → late-arrival gecikmesinin **p99'unu** ölç; pencereyi PK + `updated_at` karşılaştırmasıyla idempotent tut; pencere genişledikçe incremental'ı savunmak için partisyon budama şart.

## Enerji ve karbon: rakama dönüştürünce sürpriz

CPU saniyesini enerjiye çevirmek için **Cloud Carbon Footprint (CCF)** yaklaşımını kullandım: bir vCPU'nun ortalama gücü `MinWatts + kullanım × (MaxWatts − MinWatts)`. CCF'nin yayınladığı katsayılar GCP için 0,71–4,26 W, AWS için 0,74–3,50 W. İşlemciyi %100 meşgul varsaydığımızda (util = 1,0) bir vCPU-saat = 4,26 W·saat (GCP) ya da 3,50 W·saat (AWS).

Şebeke tarafı: Türkiye için karbon yoğunluğu Ember verisiyle **474,74 gCO2e/kWh** (2025); 2024 değeri 469,74.

Sonuç, 3 milyon satırlık tek koşu için:

| Senaryo | CPU | Enerji (GCP katsayısı) | CO2e (TR 2025 şebeke) |
| --- | ---: | ---: | ---: |
| SQLite full-refresh | 1,935 s | 0,00229 Wh | **0,00109 g** |
| SQLite incremental | 0,212 s | 0,00025 Wh | 0,00012 g |
| DuckDB full-refresh | 1,603 s | 0,00190 Wh | 0,00090 g |
| DuckDB incremental | 0,334 s | 0,00040 Wh | 0,00019 g |

Yani tek koşuda bir gramın **binde biri** mertebesinde. Ayda/yılda ne olur?

| Senaryo | Full-refresh | Incremental |
| --- | ---: | ---: |
| 1 tablo, saatlik, 3M satır | 4,7 CPU-saat · 0,01 kg CO2e/yıl | 0,5 CPU-saat · 0,001 kg |
| 1.000 tablo, saatlik, 3M satır | 4.708 CPU-saat · 20 kWh · **9,5 kg**/yıl | 516 CPU-saat · 2,2 kWh · **1,0 kg**/yıl |
| 10 tablo, saatlik, 1 milyar satır (lineer ekstrapolasyon) | 15.695 CPU-saat · 67 kWh · **31,7 kg**/yıl | 1.720 CPU-saat · 7,3 kWh · **3,5 kg**/yıl |

Bu tablo yazının en dürüst yeri: **karbon tasarrufu, 1.000 tabloyu saatlik full-refresh'leseniz bile yılda 8,5 kg.** Bir kişinin İstanbul–Ankara gidiş-dönüş uçuşunun yüzde biri mertebesinde. Yani "incremental yapalım, karbon için" cümlesi tek başına bir gerekçe değil.

Peki neden yine de önemli? Çünkü **CPU-saat** dediğimiz şey üç yerde birden harcanıyor:

- **Küme boyutu / ayırdığınız kapasite**: 4.708 CPU-saat/yıl yerine 516 CPU-saat/yıl, aynı işi yapmak için ayırmanız gereken kapasitenin ~9'da 1'i demek. Bulut/kurumsal kümede bu, doğrudan para; ve boşta bekleyen kapasite, işin kendisinden daha pahalı bir karbon kalemi.
- **Yazma / IO**: 32× az yazma; depolama, replikasyon, yedek, snapshot ve IOPS faturalarında görünür.
- **Zamanlama (SLA)**: 2,4 sn yerine 0,23 sn; saatlik bir işi 15 dakikaya sığdırmak istediğinizde bu fark pencere açar (ve karbon-duyarlı zamanlama yapabilmenizi sağlar — sonraki yazı).

Yani doğru cümle şu: **karbon, incremental kararının gerekçesi değil, göstergelerinden biri**. Kararı veren şey kapasite, süre ve maliyet; karbon bu kararın görünür bir yan etkisi. Ölçmek ise "hissettiğim gibi" demenin panzehiri.

## Pratik kontrol listesi

1. **Watermark'ı saha verisiyle belirle** — `MAX(updated_at)` + late-arrival gecikmesinin p99'u. Ölçmediğin pencereyi genişletme: 30 günlük pencere kazancı 15×'ten 1,3×'e indiriyor.
2. **Idempotent merge yaz** — PK + `updated_at` karşılaştırması (`excluded.updated_at > target.updated_at`); tekrar koşmak zarar vermesin.
3. **Partisyon + kolonar** — 10M satırın üstünde satır deposunda incremental'ın okuma maliyeti tam taramayı geçebiliyor (ölçtük). Partisyon budama olmadan "az satır" diskte az bayt okumak demiyor.
4. **Sadece kullandığın sütunları okuma** — kolonar depoda ve parquet'te sütun seçmek doğrudan IO tasarrufu.
5. **Tahmin değil, motor metriği**: `bytes scanned`, `shuffle bytes`, `written rows`. SQLite'ta bunun için buradaki gibi `rchar/wchar`, Spark'ta UI, Snowflake/BigQuery'de query profile.
6. **Full-refresh'i şurada seç**: küçük boyut/ölçüm tabloları, şema değişikliği, geriye dönük doldurma (backfill) ve doğruluğun şüpheli olduğu durumlar. "Incremental her zaman iyidir" de bir kalıp yargı.
7. **Küçük tabloda mimari kurma** — 3M satırda full-refresh 2,4 saniye. Karmaşıklığın maliyeti, tasarruftan büyük olabilir.

## Sınırlar (neyi ölçmedim)

- Bu bir **dizüstü** ölçümü: SQLite 3.53 ve DuckDB 2.0.1, 2013 model 2 çekirdekli bir işlemcide, 7 GB RAM. Dağıtık motorların (Spark, BigQuery, Snowflake) gerçek davranışı farklı — orada maliyet ağırlıklı olarak shuffle, ağ ve depolama tarafındadır.
- Dönüşüm basit: `amount * 1.06` ve `UPPER(status)`. Gerçek işte join'ler, shuffle ve geniş tablolar var; bunlar oranları değiştirir.
- **Karbon** rakamları modelle dayalı: CPU-saniyesi CCF katsayılarıyla çarpılıyor, RAM, ağ, depolama ve boşta bekleme dışarıda. (RAPL sayaçları root olmadan okunamadığı için gerçek enerji ölçülemedi.) Katsayı aralığı: GCP 4,26 W / AWS 3,50 W per vCPU; şebeke 469,74–474,74 gCO2e/kWh.
- 1 milyar satır senaryosu **lineer ekstrapolasyon**; gerçekte logaritmik büyümenin avantajlı olduğu bileşenler var, ekstrapolasyonu üst sınır gibi okumak lazım.

## Kaynaklar

- Ember / Our World in Data, [Lifecycle carbon intensity of electricity](https://ourworldindata.org/grapher/carbon-intensity-electricity) — Türkiye 2024: 469,74 · 2025: 474,74 gCO2e/kWh.
- Cloud Carbon Footprint, [Methodology — Appendix I: Energy coefficients](https://www.cloudcarbonfootprint.org/docs/methodology/) (vCPU başına min/max watt).
- Cloud Jewels (Etsy), [Estimating kWh in the cloud](https://codeascraft.com/2020/04/23/cloud-jewels-estimating-kwh-in-the-cloud/) — CCF'in dayandığı yaklaşım.
- Fershad Irani, [Adapting Cloud Carbon Footprint's methodology to website carbon estimates](https://fershad.com/writing/adapting-cloud-carbon-footprints-methodology-to-website-carbon-estimates/) — formul ve katsayıların açılımı.
- Bu yazının ölçüm kodu ve ham sonuçları: [scripts/etl-energy](https://github.com/m-karakus/m-karakus.github.io/tree/main/scripts/etl-energy) (SQLite + DuckDB, 10'ar koşu, `results/*.json`, `summary.json`).

:::info 📌 Bu serinin diğer yazıları
- **[Hangi Ağaç Hangi Şehre? 81 İl İçin Ağaçlandırma Rehberi](/blog/hangi-agac-hangi-sehir)** — 81 il tablosu + 25 tür kartı
- **[İstanbul Toplu Taşımasını Optimize Etmek](/blog/istanbul-ulasim-optimizasyonu)** — 26 hat, 4 çözücü, %6,9 bekleme kazancı
- **Dijital karbon ayak izi** — e-posta, bulut, video ne kadar tutuyor? *(yakında)*
- **[Yazılımcı için Yeşil IT: CI'ı Hangi Saatte Koşturmalı?](/blog/yesil-it-karbon-duyarli-ci)** — karbon-duyarlı zamanlama ve kaldıraçların ölçümü
:::
