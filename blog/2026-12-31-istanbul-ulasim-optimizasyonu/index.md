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

## Sonuç: bu yazı ne diyor?

Tek cümlede: **sefer planını optimize etmek küçük bir kazanç — çünkü İETT zaten talebi saatlik izliyor. Asıl sorun seferlerin nereye konduğu değil; hat tasarımı, araç kapasitesi ve hız.**

1. **Aynı filoyla %6,9 bekleme, %39,9 daha az kapasite aşımı kazanılıyor.** 5.589 seferi doğru saat/hat dağıtınca yolcu başına bekleme 2,86 → 2,66 dakika. Gerçek, ama küçük bir kaldıraç.
2. **Kazancın yarısı hatlar arası kaydırmada.** Her hattın sefer sayısı sabit kalırsa kazanç %3,1'e düşüyor. Yani soru "hangi saatte kaç sefer" değil, "hangi hattan alıp hangisine vermeli".
3. **Kapasite açığı sıklıkla kapanmıyor.** 522 hat-saatin **311'i** (%60) kapasite üstü. Günün **13 saatinde** doluluk 1,0'ın üstünde ve yolcuların **%84'ü** (469 bin / 557 bin) bu saatlerde seyahat ediyor. En yüklü saat **08:00 (doluluk 1,55)**, sonra 18:00 (1,48) ve 17:00 (1,42).
4. **Araç seçimi sonucu değil, süreyi değiştiriyor.** Problem tek kısıtlı ve ayrışabilir olduğu için numpy greedy (4 ms), SciPy `milp` (0,34 s) ve CP-SAT (3,13 s) **aynı optimal çözümü** buldu. Kısıt azken hafif araç yeter; kısıt çoğalınca (vardiya, blok, eşit aralık) CP-SAT/MIP gerekir.
5. **Açık veri bir yere kadar.** Bireysel kart geçişi ve OD matrisi KVKK nedeniyle yok; bu yüzden **hat güzergâhını değiştiren ağ tasarımı açık veriyle yapılamıyor**. Eldeki (hat×saat talep + sefer) sıklık katmanına yetiyor, ötesine yetmiyor.

## Kapasite için ne yapılmalı?

Ölçümdeki "%22 ek sefer gerekiyor" sonucu **85 yolcu/sefer** varsayımına bağlıydı. Aynı hesabı araç kapasitesine göre tekrarladım (ayrıntı: `compute.py`):

| Araç kapasitesi | Kapasite üstü yolcu | Doluluk ≤ 1,0 için sefer değişimi |
| ---: | ---: | ---: |
| 85 (solo, ayakta hariç) | %25,0 | **+%22,0** |
| 100 (solo, ayakta dahil) | %17,2 | +%4,5 |
| 150 (körüklü) | %3,9 | **−%28,6** |
| 200 (uzun körüklü) | %0,8 | −%45,4 |

![Araç kapasitesi varsayımına göre kapasite açığı ve gereken sefer değişimi](/img/istanbul-ulastirma/kapasite-arac-tipi.png)

Bu tablo işin özünü veriyor: **"kapasite açığı" büyük ölçüde bir araç tipi sorusu.** 150 kişilik körüklü araç, doluluk sorununun %84'ünü sefer sayısını artırmadan çözüyor — hatta sefer azaltma imkânı veriyor. Yani ilk refleks "daha çok sefer" değil, "aynı seferi daha büyük araçla" olmalı.

Bunu somutlaştıran taraf İETT'de zaten var: filo sayfasına göre filoda körüklü modeller var (Mercedes Capacity 249, Conecto G 387, Citaro G 88, Otokar Kent XL 120 gibi); Nisan 2026'daki yatırım haberi 662 yeni araçtan **100'ünün 150 kişilik körüklü**, 100'ünün 280 kişilik metrobüs olduğunu söylüyor (250 solo 100 kişi, 150 kısa 60 kişi, 50 elektrikli 80 kişi). İETT günde 66 bin sefer, 1,4 milyon km, 5 milyon yolculuk yapıyor; filosu %23 büyümüş. Yani araç temini var — soru **hangi hatta hangi tip aracın koşacağı.**

**Öneriler (ölçüm değil, yön):**

1. **Hat-saat bazlı araç tipi ataması yap.** Model, sefer sayısı yerine (sefer, araç tipi) çiftini seçsin: 85 kapasiteli atama +%22 sefer isterken 150'lik atama aynı konforu kuramsal alt sınır olarak %29 daha az seferle sağlıyor (her hat-saatte `ceil(yolcu/kapasite)`; eşit aralık kısıtı eklenirse fark daralır). Bu, yeni sefer değil, **mevcut filonun yeniden dağıtımı**; yatırım maliyeti sıfıra yakın.
2. **Yön ayrımını ölç.** Açık veri iki yönü birleştiriyor, dolayısıyla "sabah gidiş mi dönüş mü dolu" bilinmiyor. Yön bazlı doluluk İETT/İBB'nin turnike veya araç sayım verisinde vardır; yoksa 1 haftalık saha sayımı yeter. Bu olmadan araç tipi ataması yanlış yöne koyabilir.
3. **Pik saatlerde doluluğu tavanla.** Hedef "tüm gün ≤ 1,0" değil; önce 08:00 (1,55), 18:00 (1,48), 17:00 (1,42) saatlerindeki kapasite üstü yolcuyu erit. Bunlar toplam yükün %84'ü.
4. **Hızı bir kapasite kaldıracı olarak ele al.** Aynı filo, aynı sefer sayısı; tur süresi %10 kısalırsa aynı araçla daha fazla sefer çıkar. Ölçümü için hat bazlı seyir süresi gerekir (açık veride yok: GTFS güncel değil, İBB trafik verisi hat bazlı değil). Ölçüm: seçili 3 hatta GPS/İETT gerçek zamanlı veriyle tur süresi; müdahale: özel şerit.
5. **Raylı/metrobüs omurgasına besle.** Raylı günlük 3,08 milyon, otobüs 3,96 milyon yolcu; otobüsün işi omurgaya **besleyici** olmaya kaydıkça kapasite ihtiyacı düşer. Bu, hat tasarımı kararı — aşağıdaki bölüm.

## Ağ tasarımı için ne yapılmalı?

Önce elde ne var: 821 otobüs hattının yolcu dağılımı **çok uzun kuyruklu**:

- İlk **66 hat** otobüs yolcusunun **%50'sini**, ilk **223 hat** (hatların %27'si) **%80'ini** taşıyor
- **159 hat** (hatların %19'u) ayda 10 binden az yolcu — yani günde ~330 kişi — ve toplam otobüs yolcusunun **%0,6'sı**
- **425 hat** (hatların %52'si) ayda 50 binden az yolcuda; bu yarı, yolcuların **%6,9'unu** taşıyor

Bu, klasik bir "hat konsolidasyonu" tablosu: hatların yarısı yolcuların %7'sini taşıyor. Kaynakların bu şekilde dağılması, sık hatlar + birkaç aktarmalı omurga yerine seyrek ama çok sayıda hat anlamına geliyor.

**Öneriler:**

1. **Önce OD verisi.** Güzergâh değiştiren bir tasarım açık veriyle yapılamaz (OD yok). Yol: İBB/BELBİM ile anonimleştirilmiş turnike çifti protokolü (aynı kartın 60-90 dk içindeki iki geçişi = tek yolculuk + aktarma), yanına hanehalkı anketi veya mobil sinyal verisi. Bu olmadan yapılacak her şey **talep değil sezgi** olur.
2. **Teşhis çalışması (OD olmadan da yapılabilir):** GTFS/durak verisi + OSM yol ağıyla (a) koridor başına paralel hat sayısı, (b) durak tekrarı/örtüşme, (c) erişilebilirlik. Bu, "nerede gereksiz paralel hat var" sorusunun haritasını çıkarır ve OD çalışmasına hangi koridorlardan başlanacağını söyler.
3. **Hat kategorisi tanımla:** omurga (metrobüs, raylı bağlantılı ekspres), **besleyici** (mahalle → omurga), **ring**, **talep bazlı** (seyrek saatlerde minibüs/on-demand). Amaç her hattın bir görevi olması; bugün 821 hat çoğu koridorda aynı işi yapıyor.
4. **Pilot bir koridorla başla.** Tek bir bölgede (ör. Üsküdar–Kadıköy, ör. Esenyurt) 6 hafta: mevcut hatların örtüşmesi → 3 aday tasarım (mevcut, konsolide, besleyici ağırlıklı) → atama modeli/simülasyon (OpenTripPlanner, SUMO) → KPI: aktarma sayısı, toplam seyir süresi, 30 dk erişilebilirlik, hat-km, işletme maliyeti. Literatürde ağ tasarımı kazançları **%10-25**; İstanbul'da hangisi çıkar, ölçülür.
5. **Sosyal denge kısıtını baştan koy.** Seyrek hat "az yolcu" diye kapatılırsa mahalleler hizmetten kesilir; kamu hizmeti yükümlülüğü yolcu sayısıyla ölçülmez. Doğru alternatif: kapatma değil, **talep bazlı hizmete** dönüştürme (daha küçük araç, çağrı üzerine/az sefer, erişim korunur).
6. **Yöntem:** TNDP (ağ tasarımı) NP-hard → aday güzergâh üretimi (grid + talep ağırlıklı) + set covering/ALNS metaheuristiği + alt katmanda sıklık modeli (bu yazıdaki gibi çözücü: greedy/SciPy/CP-SAT) + atama modeliyle değerlendirme.

## Öncelik sırası (öneri)

| Sıra | İş | Maliyet | Beklenen etki | Hazırlık |
| ---: | --- | --- | --- | --- |
| 1 | Hat-saat bazlı **araç tipi** ataması (+ yön verisi) | Düşük (mevcut filo) | Kapasite aşımının çoğu, sefer artmadan | Sefer + talep verisi (var) + yön verisi |
| 2 | **Sıklık** yeniden dağıtımı (bu yazıdaki model) | Düşük | %3-7 bekleme | Var |
| 3 | **Hız / özel şerit** pilotu | Orta (altyapı) | Aynı filoyla daha çok sefer | Hat bazlı tur süresi ölçümü |
| 4 | **Ağ tasarımı** (hat konsolidasyonu) | Yüksek (OD + pilot) | Literatürde %10-25 | OD protokolü |

Bu sıranın mantığı: 1 ve 2 bugünkü veriyle yapılabilir ve mevcut filoyu yeniden düzenlediği için "bedava" sayılır; 3 ölçüm gerektirir; 4 ise veri protokolü olmadan başlamaz. **Bu yazıdaki model 2. satırı ölçüyor**; ilk satır da aynı veriyle genişletilebilir (sefer kararının yanına araç tipi değişkeni koymak).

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
- İETT — [Otobüs Filosu](https://iett.istanbul/icerik/otobus-filosu) (marka/araç listesi) ve [662 yeni araç duyurusu, 3 Nisan 2026](https://iett.istanbul/arsiv/38441/ett-flosuna-662-adet-yen-arac-kazandryor) (100 körüklü 150 kişilik, 100 metrobüs 280 kişilik vb.)
- İETT — [Stratejik Plan 2026–2030](https://iett.istanbul/BBImages/Slider/Image/sp20262030-5104.pdf) (filo yatırımı, 21 m/200 ve 25 m/280 kişilik araçlar)
- İETT — [RouteDetail](https://iett.istanbul/RouteDetail?hkod=34) hat sayfası + `GetScheduledDepartureTimes` uç noktası
- *Metaheuristics for the transit route network design problem: a review and comparative analysis*, Springer 2019
- *Optimizing Bus Frequencies under Uncertain Demand*, Mathematical Problems in Engineering, 2013
- Bu yazının kodu ve ham çıktıları: [scripts/istanbul-ulastirma](https://github.com/m-karakus/m-karakus.github.io/tree/main/scripts/istanbul-ulastirma)

:::info 📌 Bu serinin diğer yazıları
- **[Hangi Ağaç Hangi Şehre? 81 İl İçin Ağaçlandırma Rehberi](/blog/hangi-agac-hangi-sehir)** — 81 il tablosu + 25 tür kartı
- **[Veri Boru Hattının Karbonu: Full-Refresh mi Incremental mı?](/blog/etl-karbon-ayak-izi)** — 3 milyon satırda ölçümlü karbon farkı
- **[Yazılımcı için Yeşil IT: CI'ı Hangi Saatte Koşturmalı?](/blog/yesil-it-karbon-duyarli-ci)** — karbon-duyarlı zamanlama, ölçümlü kaldıraçlar
:::
