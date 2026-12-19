# 🧪 Deney Günlüğü

ML modelinde yapılan her iyileştirme denemesi buraya kaydedilir. Başarısız deneyler de silinmez, onlar da öğreticidir.

**Ortak kurulum (tüm deneyler):**
- Walk-forward doğrulama: her yıl başında yeniden eğitim, test yılları 2019-2026, purging ile.
- 81 hisse (en az 5 yıllık geçmiş), yaklaşık 158 bin test satırı.
- Hedef: yarının açılışında al, 5 işlem günü sonraki açılışta sat; getiri TL bazında > 0 mı?
- Çıta: "hep yükselir" tahmini %54,4 doğruluk (TL'deki enflasyon kaynaklı yukarı yönlü eğilim yüzünden %50 değil).

| # | Tarih | Ne değişti? | Sonuç (2019-2026) | Çıtaya göre | Yorum |
|---|---|---|---|---|---|
| 1 | 2026-11-25 | İlk deney: 21 özellik (hisse + endeks + kur + makro), 5 model | LightGBM: doğruluk %47,8, AUC 0,476. Lojistik: %50,9, AUC 0,517 | ❌ Hepsi altında | Ağaç modelleri AUC < 0,5: sistematik olarak ters tahmin. 2022'de LightGBM %38 |
| 2 | 2026-11-25 | Teşhis: özellik setleri karşılaştırıldı (hepsi / makro hariç / sadece hisseye özgü) | LightGBM: %47,8 → %50,5 → **%52,1**, AUC 0,476 → 0,501 → **0,516**. 2022: %38 → %49 → %56 | ❌ Hâlâ altında | En önemli 7 özelliğin 7'si piyasa geneli özellikti (reel faiz başta). Model hisse seçimi yerine "piyasa zamanlaması" öğreniyor ve rejim değişiminde (2022, %80 enflasyon) çöküyordu. **Karar:** varsayılan setten piyasa geneli özellikler çıkarıldı |
| 3 | 2026-11-25 | Hiyerarşik yaklaşım (temiz özelliklerle): ortak model, korelasyon grupları (5 grup), hisseye göre ince ayar (+40 ağaç) | Ortak: %52,1 / 0,516. Grup: %52,0 / 0,516. İnce ayar: **%52,3** / 0,516 | ❌ Doğrulukta altında | Farklar 0,3 puanın altında, anlamlı değil. Hisseye özel ince ayar belirgin bir kazanç getirmedi. Varsayılan: ince ayar (en yüksek doğruluk, güçlü sinyal isabeti) |
| 4 | 2026-11-25 | Olasılık eşiği: sadece model emin olduğunda sinyal | p > 0,60: kapsama %14, isabet **%57,9**, ort. 5g getiri **%1,43** (tüm günler: %1,01) | ✅ Seçili dilimde çıtanın üstünde | Model en emin olduğu %14'lük dilimde 5 günde ortalamanın 0,42 puan üstünde getiri yakaladı. Komisyon (%0,2 gidiş-dönüş) sonrası anlamlı mı? → Aşama 3 backtest |
| 5 | 2026-11-25 | Hedef değişikliği: 20 günlük gelecek volatilitesi (regresyon) | LightGBM: ort. hata 0,110, R² 0,20, sıralama korelasyonu 0,50. Çıta (geçmiş vol): 0,140, R² -0,17, 0,42 | ✅ Her yıl çıtanın üstünde | Volatilite yön tahmininden çok daha tahmin edilebilir (volatilite kümelenmesi). Risk yönetimi için kullanılabilir |

**Hatırlatma:** Doğruluk birden %65'in üstüne çıkarsa önce veri sızıntısı (look-ahead bias) ve aşırı öğrenme kontrol edilir, sonuç ondan sonra kabul edilir. Bu deneylerde alarm tetiklenmedi.

## Sıradaki deney fikirleri
- Piyasa geneli özellikleri seviye değil **değişim** olarak eklemek (ör. enflasyondaki aylık değişim): rejim seviyesine bağımlılığı azaltabilir.
- Hedefi göreli tanımlamak (o gün hisselerin ortanca getirisini geçer mi?): piyasa etkisini tamamen çıkarır.
- Hiperparametre ayarı: sadece eğitim dönemi içinde iç walk-forward ile.
- Volatilite tahminini backtest'te pozisyon büyüklüğü için kullanmak.


## Aşama 3: Backtest ile doğrulama (2026-11-25)

| # | Ne test edildi? | Sonuç (2019-01 → 2026-11, maliyet işlem başı %0,15) | Hüküm |
|---|---|---|---|
| 6 | ML ilk 10 portföyü (5 günde bir dengeleme), eşik 0,60 ve 0,50 | Yıllık %34,9 / %35,3; eşit ağırlıklı 81 hisse %56,2; rastgele 10 hisse %37,7; XU100 %39,0 | ❌ Model rastgele seçimi bile geçmiyor |
| 7 | Volatilite tahminine göre ağırlık (ters volatilite) | %34,9, maks. düşüş -%34,9 (eşit ağırlıklı ML: -%35,5) | ➖ Etkisi yok denecek kadar küçük |
| 8 | Maliyet duyarlılığı | Maliyet sıfırken ML %43,6-49,9, eşit ağırlık %56,3 | ❌ Sorun sadece maliyet değil; maliyetsiz de geride |
| 9 | Nakit faizi | ML 0,60 zamanın %44'ünde nakitte; faiz olmadan yıllık %19,3 | ⚠️ Seçici eşiğin görünen getirisinin büyük kısmı faiz |

**Ders:** Deney 4'teki "güçlü sinyalde ort. 5g getiri %1,43, ortalama %1,01" sonucu, farklı günlerin hisseleri havuzlanarak hesaplandı. Bu fark büyük ölçüde zamanlamadan (piyasanın genel olarak yükseldiği günler) geliyor; aynı gün içinde hisse seçimi (portföyün yaptığı iş) için bir avantaj sağlamıyor. Bundan sonra model değerlendirmesinde **gün içi sıralama metrikleri** (ör. günlük ilk-son dilim farkı, günlük AUC ortalaması) ana metrik olmalı.

## Mum ve formasyon özellikleri, v2 (2026-12-14)

Ölçütler sonuç görülmeden yazıldı. Ana ölçü: günlük AUC farkı (×100), 81 hisse, 2019-2026, 5 tohum, %95 blok bootstrap.

| # | Ne test edildi? | Sonuç | Hüküm |
|---|---|---|---|
| 10 | 18 mum + 10 grafik formasyonu özelliği birlikte (ana ölçü) | +0,14 [−0,18; +0,47] | ❌ Ölçüt sağlanmadı |
| 11 | Yalnız formasyonlar (ikili dip/tepe, OBO, üçgen, bayrak, destek/direnç) | −0,10 [−0,41; +0,21] | ❌ Katkı yok |
| 12 | Yalnız mumlar (keşif) | +0,25 [+0,06; +0,44]; kendi plasebosuna göre +0,30 [+0,09; +0,51]; doğruluk %52,2, değişmedi | ➖ Küçük sıralama katkısı; v2 olarak ileri teste alındı |
| 13 | KAP haber etiketleri (2021-2026) | +0,08 [−0,26; +0,43] | ❌ Modele eklenmedi |

**Not:** Deney 12 birkaç varyanttan biriydi ve ana ölçü değildi. Etki çok küçük olduğu için ileri testin bunu istatistiksel olarak doğrulaması yıllar sürer; ileri test esas olarak belirgin bir bozulma olup olmadığını gösterir.

## v3: mum + formasyon + haber ileri teste alındı (2026-12-14)

Geçmiş testte (2021-2026, 3 tohum) belirgin katkı görülmedi; canlı sonucun görülmesi için yine de v1 ve v2'nin yanında çalıştırılıyor.

| | v1 | v2 (mum) | v3 (mum + formasyon + haber) |
|---|---|---|---|
| Günlük AUC ×100 | 51,96 | 52,25 | 52,18 |
| Doğruluk | %52,7 | %52,7 | %51,9 |
| p > 0,60 payı / isabeti | %15 / %58,0 | %14 / %58,4 | %35 / %54,5 |

v3 − v1: +0,22 [−0,55; +1,04]. v3 − v2: −0,07 [−0,84; +0,72]. v3'ün eğitimi 2020-04'ten başladığı için "güçlü al" eşiğini çok daha sık aşar; güçlü al sayıları modeller arasında doğrudan karşılaştırılmaz, ana ölçü **sıralama gücüdür** (günlük AUC).

**İleri test kuralı (sonuç görülmeden yazıldı):** İlk bakış, ilk 5 tahmin gününün sonucu dolunca (en erken 28.12.2026). Bu bakış yalnız sistemin düzgün çalıştığını ve büyük bir bozulma olmadığını kontrol eder; model seçimi için yeterli değildir.

## v4: v3 + çeyreklik bilanço ileri teste alındı (2026-12-19)

15-16.12'deki denemede v4 (v3 + 11 temel analiz özelliği: F/K, PD/DD, satış/piyasa değeri, özkaynak kârlılığı, net marj, borç/özkaynak, reel kâr ve satış büyümesi, çeyrek sürprizi, son rapordan bu yana geçen gün, piyasa değeri) v3'e göre iyileşme göstermedi: v4 − v3 −0,22 [−1,01; +0,54], doğruluk %51,7. Canlıda nasıl davrandığını görmek için v1, v2 ve v3'ün yanında çalıştırılıyor; ilk tahmin 21.12.2026.

- Eğitim dönemi ve hisseler v3 ile aynı (2020-04 → 2026-11-16, 133.301 satır); tek fark temel özellikler.
- Veriler depoda: `ileri_test/v4/temel/` (İş Yatırım mali tablolarından kullanılan kalemler ve KAP'taki yayın zamanları). Bir çeyreğin rakamları raporun KAP'ta yayınlandığı andan itibaren kullanılır (19:35'ten sonra gelen rapor ertesi güne sayılır).
- Yeni çeyrek raporu KAP'ta görülünce o hisse için İş Yatırım'dan yalnız o yıl istenir. Alınamazsa v4 eldeki son çeyrekle tahmin yazar, ertesi akşam yeniden dener.
- v1-v3 karşılaştırması v4'ün geç başlaması yüzünden kısalmasın diye v4 dahil karşılaştırma ayrı gösterilir.
