---
title: "İstanbul Toplu Taşımasını Optimize Etmek: İBB Açık Verisiyle Sefer Planı, %6,9 Bekleme Kazancı ve Çözücü Karşılaştırması"
description: "İBB'nin saatlik toplu taşıma ve trafik verisi + İETT sefer saatleriyle 26 hattı optimize ettim: CP-SAT, SciPy milp (HiGHS) ve numpy greedy aynı optimal çözümü buldu; aynı filoyla bekleme %6,9, kapasite aşımı %39,9 azalıyor. Bireysel İstanbul Kart/OD verisi açık veride yok — modeli ondan bağımsız kurdum."
slug: istanbul-ulasim-optimizasyonu
authors: [metin]
tags: [environment, ai]
---

İstanbul'un toplu taşıması hakkında konuşmak kolay: "seferler yetersiz", "hatlar kötü planlanmış", "otobüsler dolu". Zor olan, bunu **sayıya** dökmek. Bu yazıda İBB'nin açık verisini indirip İETT'nin yayımladığı sefer saatleriyle birleştirdim ve soruyu ölçülebilir hale getirdim: aynı sayıda seferle, seferler doğru saatlere ve doğru hatlara dağıtılsa ne kazanılır?

Cevap: **aynı filoyla bekleme süresi %6,9, kapasite üstü yolcu %39,9 azalıyor.** Hem de tek kısıtlı, ayrışabilir bir problem olduğu için numpy ile 4 milisaniyede çözülüyor. Yanı sıra 4 farklı çözücüyü (OR-Tools CP-SAT, SciPy `milp`/HiGHS, numpy greedy, SciPy SLSQP) aynı modelde yarıştırdım — hangi katmanda hangi aracın mantıklı olduğu net çıktı.

<!-- truncate -->

## Veri: İBB açık verisinde gerçekten ne var?

Veri kaynağı `data.ibb.gov.tr` — kayıt olmadan, CSV olarak indirilebiliyor. Doğruladığım dört set:

| Veri | Boyut / kapsam | İçerik |
| --- | --- | --- |
| **Saatlik Toplu Ulaşım** (BELBİM) | Ocak 2024: 1,65 GB · **16,7 M satır** | `transition_date`, `transition_hour`, `transport_type_id` (1 otobüs, 2 raylı, 3 deniz), `line`, `line_name`, `transfer_type` (Normal/Aktarma), `number_of_passage`, `number_of_passenger`, `product_kind`, `town` |
| **Saatlik Trafik Yoğunluk** | Eylül 2024: 137 MB · 1,72 M satır | `DATE_TIME`, `LATITUDE`, `LONGITUDE`, `GEOHASH`, `AVERAGE_SPEED`, `NUMBER_OF_VEHICLES` (2.460 hücre × 720 saat) |
| **İETT sefer saatleri** | 30 hattın 29'u | iett.istanbul hat sayfası → iş günü / cumartesi / pazar kalkış saatleri, iki yön |
| **Toplu Ulaşım GTFS** | metro, Marmaray, minibüs, şehir hatları… | durak, geometri, tarife — ama **"bu veri güncellenmeyecektir"** (son güncellemeler 2021–2023) |

Ocak 2024 verisinin özeti (hesapladım, uydurmadım):

- Hafta içi günlük ortalama **7,19 M yolcu** — otobüs 3,96 M · raylı 3,08 M · deniz 0,15 M
- Aylık 203,0 M yolcu / 208,4 M geçiş; **aktarma payı %8,9** (18,1 M)
- 885 hat, 39 ilçe; en yoğun saat **18:00** (aylık 18,3 M yolcu), en sakin 03:00 (68,7 bin)
- Ürün dağılımı: indirimli %48,3 · tam %34,7 · ücretsiz %13,5
- Trafik tarafı (Eylül 2024): ortalama hız 56,6 km/h, akşam 16–19 arası **53,8**, gece 02–05 arası **60,4** — aynı hücrelerde araç sayısı 144'e karşı 41

### Açık veride OLMAYAN şey: bireysel kart ve OD matrisi

Bu, işin en kritik noktası ve planı erken değiştiriyor: **İstanbul Kart basış/aktarma kayıtları bireyseldir, yayımlanmaz** (KVKK). BELBİM yalnızca **agregat** veri yayımlıyor: hat × saat × ilçe düzeyinde toplam yolcu. Aynı sebeple **OD (nereden nereye) matrisi de yok.**

Bunu aşmanın yolları:

1. İBB/BELBİM ile anonimleştirilmiş veri paylaşım protokolü (turnike çifti → OD)
2. Hanehalkı ulaşım anketi / İBB yolculuk araştırmaları
3. Operatör bazlı mobil sinyal verisi (ticari)
4. Aktarma zincirlerinden çıkarım — ancak açık veride kart kimliği yok, bu yüzden **mümkün değil**

Yani açık veriyle yapılabilecek olan şu: **hat × saat talebi** ve **hat bazlı sefer arzı**. Bu ikisiyle sıklık (frekans) optimizasyonu kurulabilir; hatların nereden geçtiğini değiştiren **ağ tasarımı için ise OD şart.** Bu yazıdaki model bu yüzden sıklık katmanında kalıyor.

## Model: aynı seferi doğru yere koy

Tek soru: her hattın her saatine kaç sefer konmalı?

- Talep: İBB saatlik verisi → hat × saat, hafta içi 23 günün ortalaması
- Arz: İETT sefer saatleri → iş günü, iki yön toplamı, saat başına sefer
- Kapasite: **85 yolcu/sefer** (körüklü araç ve ayakta hariç, muhafazakâr)
- Bekleme: rastgele varan yolcu için yarı headway → `30 / sefer` dakika
- Amaç: `Σ bekleme (yolcu-dk) + 100 × Σ kapasite üstü yolcu`

Kapsam: en çok yolcu taşıyan 30 otobüs hattından **26'sı**. Elenenler: metrobüs 34 (frekans tablosu ayrı) ve 34A (tabloda 06, 10–14 saatleri yok — metrobüs frekansı için imkânsız, parse eksik), 11ÜS (yolcu/sefer oranı 328 — sefer listesi eksik), 132V (sefer verisi 404).

Sonuçta 26 hat, **522 hat-saat**, hafta içi **557.335 yolcu/gün**, **5.589 planlı sefer/gün**.

![26 hattın saatlik talebi ve planlı sefer sayısı](/img/istanbul-ulastirma/saatlik-talep-arz.png)

Grafikte ilk ders var: **sefer planı talebi zaten iyi izliyor.** Talep 08:00'de 44,2 bin yolcuyla zirve yapıyor, sefer 07:00'de 404 ile zirvede. 18:00'de 38,9 bin yolcuya 308 sefer. Yani "İETT saatlere hiç bakmıyor" cümlesi doğru değil; plan saatlik profili izliyor.

## Mevcut plan: nerede kötü?

| Ölçüm | Değer |
| --- | ---: |
| Planlı sefer / gün | 5.589 |
| Toplam bekleme | 1.594.293 yolcu-dakika |
| **Yolcu başına ortalama bekleme** | **2,86 dk** |
| Kapasite üstü yolcu | 139.287 (%25) |
| Kapasite üstü hat-saat | **311 / 522 (%60)** |
| Ortalama doluluk | 1,20 |
| Maksimum doluluk | **3,74** |

Yani 522 hat-saatin 311'inde talep, 85 yolcu × sefer sayısının üstünde. Yolcuların dörtte biri, tanım gereği "kapasite üstü" seferlerde. Bu, sıklık dağıtımından önce **filo/kapasite** sorunu olduğunu söylüyor.

## Üç senaryo, üç sonuç

**A. Aynı filo (toplam sefer sabit), seferleri doğru saatlere/hatlara dağıt**

Seferler hatlar arasında da kayabiliyorsa **bekleme −%6,9**, kapasite üstü yolcu **−%39,9**:

| | Mevcut | Optimize | Fark |
| --- | ---: | ---: | ---: |
| Toplam sefer | 5.589 | 5.589 | 0 |
| Toplam bekleme | 1.594.293 | 1.484.299 | **−%6,9** |
| Yolcu başına bekleme | 2,86 dk | 2,66 dk | −0,20 dk |
| Kapasite üstü yolcu | 139.287 | 83.717 | **−%39,9** |

Her hattın kendi toplam seferi sabit tutulursa kazanç **−%3,1** bekleme / **−%17,7** kapasite aşımı. Aradaki fark dersin kendisi: kazancın yarısı **hatlar arası** kaydırmadan geliyor.

**B. Bekleme sabit kalsın, sefer sayısı en aza insin: −%4,1 sefer** (5.358 sefer).

**C. Her hat-saatte doluluk ≤ 1,0 olsun: +%22 sefer** (6.817). Yani bugünkü sefer sayısı konforlu bir doluluk için yetmiyor.

## Aynı modeli 4 araçla çözdüm

Kritik nokta: bu model **tek kısıtlı, ayrışabilir** — her hat-saat kendi içinde konveks, arada tek bir bütçe kısıtı var. Bu yüzden seçilen aracın türü sonucu değiştirmiyor, sadece süreyi değiştiriyor:

| Yöntem | Süre | Bekleme | Kapasite üstü | Optimal? |
| --- | ---: | ---: | ---: | --- |
| Mevcut plan | — | 1.594.293 | 139.287 | — |
| **numpy greedy** (çözücü yok) | **0,045 s** | 1.484.299 | 83.717 | aynı optimum |
| **SciPy `milp`** (HiGHS) | **0,34 s** | 1.484.299 | 83.717 | OPTIMAL |
| **OR-Tools CP-SAT** | 3,13 s | 1.484.299 | 83.717 | OPTIMAL |
| SciPy SLSQP (sürekli + yuvarlama) | 151,8 s | 1.465.201 | 86.544 | yakınsamadı, kısıt ihlali |

![Çözücü süresi ve amaç değeri karşılaştırması](/img/istanbul-ulastirma/cozucu-karsilastirma.png)

Dört ders:

1. **Üç çözücü birebir aynı optimal çözümü buldu.** Problem ayrışabilir olduğu için "en yüksek marjinal faydayı ekle" kuralı zaten optimali veriyor. Karmaşık çözücüye gerek yok.
2. **SciPy `milp`, CP-SAT'tan 9× hızlı ve ikisi de optimal** — çünkü HiGHS doğrusal tam sayı modelinin LP gevşetmesini kullanıyor; CP-SAT genel amaçlı bir kısıt programlama motoru.
3. **SLSQP sürekli çözücü burada yanlış araç**: tam sayı kısıtı yokmuş gibi davranıp yuvarlayınca kısıtlar bozuluyor, 151 saniyede daha kötü bir noktaya gidiyor.
4. **Ölçek büyüdükçe motor seçimi değişir.** 522 değişkenli bu modele greedy yeter; ama araç blokları, şoför vardiyası ve eşit aralık (regularity) kısıtları eklendiğinde problem ayrışabilirlikten çıkar ve CP-SAT ya da MIP öne geçer.

### Hangi katman, hangi araç

| Karar katmanı | Yapı | Araç |
| --- | --- | --- |
| Talep / OD tahmini | ML, zaman serisi | LightGBM, statsmodels |
| Sıklık (tek bütçe kısıtı, ayrışabilir) | konveks + 1 kısıt | **numpy greedy** veya **SciPy `milp`** |
| Sıklık + eşit aralık + min/maks | çok kısıtlı tam sayı | **OR-Tools CP-SAT** |
| Araç blokları / şoför vardiyası | set partitioning, 10⁵+ değişken | MIP: HiGHS / SCIP / Gurobi |
| Servis / ring / minibüs rotası | CVRP, VRPTW | **OR-Tools Routing** |
| Hat/ağ tasarımı (TNDP) | NP-hard, değerlendirme simülasyon | metaheuristik (ALNS, SA, GA) + alt katman çözücüleri |
| Değerlendirme | atama + simülasyon | SUMO, MATSim, OpenTripPlanner |

"AI" bu işin optimizasyon motoru değil; en değerli yeri **talep/OD tahmini** (girdiyi iyileştirmek) ve çok büyük ağ tasarımında aramayı yönlendirmek (surrogate/RL). Kısıt garantisi isteyen yerde hâlâ çözücü kullanılıyor.

## Gerçekçi beklenti: asıl kazanç nerede?

Bu ölçümün kendisi beklentiyi de kalibre ediyor. Sıklık yeniden dağıtımı %3–7 kazandırıyor çünkü İETT zaten saatlik talep profilini izliyor. Literatürde büyük kazançlar başka katmanlarda:

| Kaldıraç | Tipik kazanç | Kaynak |
| --- | --- | --- |
| Sefer sıklığı yeniden dağıtımı | %3–10 bekleme / sefer | bu ölçüm |
| Ağ / hat tasarımı (TNDP metaheuristik) | **%10–25** | *Metaheuristics for the transit network design problem* (Springer, 2019) |
| Fiyat/kapasite karışımı (gelişen şehir) | ~%10 işletme maliyeti | *Optimizing bus frequencies under uncertain demand* (Wiley, 2013) |
| Paratransit rota + vardiya (CP) | %10–30 | *Paratransit optimization with CP* (arXiv) |
| Hız (özel şerit → tur süresi ↓) | aynı filoyla daha çok sefer | ayrı saha ölçümü gerekir |

Bu yüzden ölçümün bize söylediği şey şu: **İstanbul'da sıklık optimizasyonu küçük bir kaldıraç; büyük olan hat tasarımı, hız (özel şerit) ve kapasite.** Ve kapasite açığı (%22 ek sefer ihtiyacı) sıklık dağıtımıyla kapanmıyor.

## Sınırlar (neyi ölçmedim)

- İBB verisi **hat bazlı toplam**: iki yön birleşik, aktarma dahil; **yön ayrımı ve OD yok**. Bu yüzden model tek yön varsayıp iki yönü topladı.
- Kapasite 85 ve bekleme modeli (yarı headway) basitleştirme: körüklü araç, ayakta yolcu, araç düzensizliği (*bunching*), aktarma beklemesi hesapta yok.
- Sefer saatleri İETT'nin hat sayfasından geldi (resmî API dokümanlı değil); sayfa HTML entity ile geldiği için parametrelerin `html.unescape` edilmesi gerekiyor, aksi halde POST 500 dönüyor. Metrobüs ve 3 hat kapsam dışı.
- Veri güncelliği: İBB saatlik setleri 2024–2025'te durmuş görünüyor, GTFS "güncellenmeyecek". Canlı karar için İBB/BELBİM ile veri akışı anlaşması şart; bu ölçüm tarihsel bir anlık görüntü.
- Optimizasyon bir **taslak**: trafik hızı verisiyle sefer süreleri (turlama) hesaba katılmadı, sabit varsayıldı.

## Kaynaklar

- İBB Açık Veri — [Saatlik Toplu Ulaşım Veri Seti](https://data.ibb.gov.tr/dataset/hourly-public-transport-data-set) (BELBİM, aylık CSV) ve [Saatlik Trafik Yoğunluk Veri Seti](https://data.ibb.gov.tr/dataset/hourly-traffic-density-data-set)
- İBB Açık Veri — [Toplu Ulaşım GTFS Verisi](https://data.ibb.gov.tr/dataset/public-transport-gtfs-data) ("güncellenmeyecektir" notuyla)
- İBB Açık Veri — [Veri İstekleri](https://data.ibb.gov.tr/datarequest) (yayında olmayan veri için resmî kanal)
- İETT — [RouteDetail](https://iett.istanbul/RouteDetail?hkod=34) hat sayfası + `GetScheduledDepartureTimes` uç noktası
- *Metaheuristics for the transit route network design problem: a review and comparative analysis*, Springer 2019
- *Optimizing Bus Frequencies under Uncertain Demand*, Mathematical Problems in Engineering, 2013
- Bu yazının kodu ve ham çıktıları: [scripts/istanbul-ulastirma](https://github.com/m-karakus/m-karakus.github.io/tree/main/scripts/istanbul-ulastirma)

:::info 📌 Bu serinin diğer yazıları
- **[Hangi Ağaç Hangi Şehre? 81 İl İçin Ağaçlandırma Rehberi](/blog/hangi-agac-hangi-sehir)** — 81 il tablosu + 25 tür kartı
- **[Veri Boru Hattının Karbonu: Full-Refresh mi Incremental mı?](/blog/etl-karbon-ayak-izi)** — 3 milyon satırda ölçümlü karbon farkı
- **[Yazılımcı için Yeşil IT: CI'ı Hangi Saatte Koşturmalı?](/blog/yesil-it-karbon-duyarli-ci)** — karbon-duyarlı zamanlama, ölçümlü kaldıraçlar
:::
