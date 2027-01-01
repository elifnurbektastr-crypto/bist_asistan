# Borsa İstanbul Hisselerinde Beş Günlük Yön Tahmini: Dondurulmuş Modellerle Geçmiş ve Canlı Test

*Taslak. Canlı sayıların son güncellemesi: <!--c:tarih-->31.12.2026<!--/-->. Ön bulgular içerir; hakem değerlendirmesinden geçmemiştir.*

Yazar: Elifnur Bektaş, İstanbul Gedik Üniversitesi, Yönetim Bilişim Sistemleri Bölümü (lisans öğrencisi, 2. sınıf)

İletişim: elifnurbektas.tr@gmail.com, https://github.com/elifnurbektastr-crypto

ORCID: https://orcid.org/0009-0000-4944-0726

## 1. Özet

**Amaç.** Bu çalışmada, Borsa İstanbul (BIST) hisselerinin beş işlem günlük getiri yönünün makine öğrenmesiyle tahmin edilip edilemeyeceği incelendi. **Veri.** Fiyat, Kamuyu Aydınlatma Platformu (KAP) bildirimi ve çeyreklik bilanço verileri kullanıldı; geçmiş testte 2021-2026 döneminde 81 hisse için model başına <!--g:tahmin-->119.425<!--/--> tahmin değerlendirildi. **Yöntem.** Bilgi kümesi giderek genişleyen dört LightGBM modeli (v1-v4) ileriye yürüyen doğrulamayla sınandı. Modeller donduruldu ve her tahminin seans açılmadan parmak iziyle kaydedildiği bir canlı test başlatıldı. **Bulgu.** Geçmiş testte doğruluk %<!--g:v4.dogruluk-->51,70<!--/--> ile %<!--g:v2.dogruluk-->52,82<!--/--> arasında kaldı; "hep yükselir" kuralının doğruluğu %<!--g:hep_yukselir-->53,0<!--/--> idi. Aynı gün içinde hisseleri sıralama gücü (günlük AUC ×100) <!--g:v1.auc-->52,03<!--/--> ile <!--g:v2.auc-->52,31<!--/--> arasında hesaplandı ve rastgele sıralamanın (50) az üzerindeydi. Canlı testte v1 için <!--c:v1.gun-->14<!--/--> gün sonuçlandı; doğruluk %<!--c:v1.dogruluk-->52,9<!--/-->, aynı günlerde "hep yükselir" oranı %<!--c:v1.hep_yukselir-->48,1<!--/-->, "hep düşer" oranı %<!--c:v1.hep_duser-->51,9<!--/--> oldu. **Sonuç.** Geçmiş testte zayıf bir sıralama bilgisi gözlendi, ancak yön doğruluğunda "hep yükselir" kuralına üstünlük gösterilemedi. Formasyon, haber ve bilanço bilgisinin ek katkısı ayırt edilemedi; mum bilgisinde görülen küçük fark keşif amaçlıdır ve doğrulanmadı. Modelleri düzenli yeniden eğitmenin iyileşme sağladığı da gösterilemedi. Canlı dönem, bu sonuçları sınamak ve modeller arasında seçim yapmak için henüz kısadır.

**Anahtar kelimeler:** Borsa İstanbul, yön tahmini, LightGBM, ileriye yürüyen doğrulama, canlı test

### Abstract

**Purpose.** This study examined whether the five-trading-day return direction of Borsa Istanbul (BIST) stocks can be predicted with machine learning. **Data.** Prices, Public Disclosure Platform (KAP) announcements and quarterly financial statements were used; in the historical test, <!--g:tahmin:en-->119,425<!--/--> predictions per model were evaluated for 81 stocks over 2021-2026. **Method.** Four LightGBM models (v1-v4) with progressively larger information sets were assessed with walk-forward validation. The models were then frozen, and a live test was started in which every prediction is recorded with a cryptographic hash before the next session opens. **Findings.** Historical accuracy ranged from <!--g:v4.dogruluk:en-->51.70<!--/-->% to <!--g:v2.dogruluk:en-->52.82<!--/-->%, whereas the "always up" rule reached <!--g:hep_yukselir:en-->53.0<!--/-->%. The ability to rank stocks within a day (daily AUC ×100) was between <!--g:v1.auc:en-->52.03<!--/--> and <!--g:v2.auc:en-->52.31<!--/-->, slightly above random ranking (50). In the live test, <!--c:v1.gun:en-->14<!--/--> days were completed for v1; accuracy was <!--c:v1.dogruluk:en-->52.9<!--/-->% against <!--c:v1.hep_yukselir:en-->48.1<!--/-->% for "always up" and <!--c:v1.hep_duser:en-->51.9<!--/-->% for "always down" on the same days. **Conclusion.** In the historical test, weak ranking information was observed, but no directional advantage over the "always up" rule was shown. The additional contribution of chart-pattern, news and balance-sheet information could not be distinguished; a small difference seen with candlestick information is exploratory and unconfirmed. Regular retraining was not shown to improve the models either. The live period is still too short to test these findings or to choose between models.

**Keywords:** Borsa Istanbul, direction prediction, LightGBM, walk-forward validation, live test

## 2. Giriş

### 2.1 Problem

Hisse yönünü tahmin eden modellerin geçmiş veride iyi görünmesi kolaydır: seçilen dönem, denenen model sayısı ve geleceğe ait bilginin farkında olmadan kullanılması sonucu iyimser gösterebilir. Yüksek enflasyonlu dönemlerde Türk lirası getirilerin çoğunlukla pozitif olması da doğruluk oranını tek başına yanıltıcı kılar. Bu nedenle modelin yalnız geçmişte değil, sonucu gerçekten bilinmeyen günlerde ve basit kurallarla karşılaştırılarak sınanması gerekli görüldü.

### 2.2 Araştırma soruları ve hipotezler

- **AS1.** Modeller beş günlük yönü "hep yükselir" kuralından daha doğru tahmin ediyor mu? H1: Doğruluk farkı sıfırdan büyüktür.
- **AS2.** Modeller aynı gün içinde yükselecek hisseleri düşeceklerden ayırabiliyor mu? H2: Günlük AUC 0,50'den büyüktür.
- **AS3.** Mum, formasyon, haber ve bilanço bilgisi fiyat göstergelerine katkı sağlıyor mu? H3: v2, v3 ve v4'ün günlük AUC değeri v1'den büyüktür.
- **AS4.** Geçmiş testteki sonuçlar canlı testte sürüyor mu?
- **AS5.** Düzenli yeniden eğitim ve önceki hatalara ağırlık verilmesi donmuş modele göre iyileşme sağlıyor mu?

### 2.3 Katkı

Çalışmanın katkısı üç noktada özetlenebilir: tahminlerin seans açılmadan kaydedilip zincirleme parmak iziyle korunması; bilgi kümelerinin aynı düzende adım adım karşılaştırılması; olumsuz sonuçların da raporlanması.

## 3. Literatür

Aşağıdaki eserler açılıp okundu; Fama (1970), Harvey vd. (2014) ve Künsch (1989) için bu çalışmayla ilgili bölümler okundu. Kaynaklar 29-30.12.2026'da denetlendi.

**Etkin piyasa.** Fama (1970), piyasa etkinliğini fiyatların yansıttığı bilgiye göre zayıf, yarı güçlü ve güçlü biçim olarak ayırdı. Günlük getirilerde küçük bir bağımlılık bulunduğunu, ancak bundan yararlanan kuralların beklenen kazancının işlem maliyetiyle ortadan kalkacağını belirtti. Bu çalışmada v1 ve v2 ağırlıklı olarak geçmiş fiyat bilgisine, v3 ve v4 ise buna ek olarak kamuya açık haber ve bilanço bilgisine dayanır. Özdemir (2022), BIST 100 endeksinin Ekim 2011-Ekim 2021 dönemindeki günlük, haftalık ve aylık kapanışlarını runs, varyans oranı ve birim kök testleriyle inceledi ve endeksin zayıf formda etkin olduğu sonucuna vardı. Hailu ve Vural (2020) ise 2010-2019 haftalık verisiyle altı banka hissesi ile BIST 100 ve BIST Banka endekslerini inceledi; testler çelişen sonuçlar verdi ve yazarlar genel bir hüküm vermenin güç olduğunu belirtti.

**Makine öğrenmesiyle getiri tahmini.** Gu vd. (2020), 1957-2016 döneminde yaklaşık 30.000 ABD hissesinde yöntemleri karşılaştırdı; ağaçların ve sinir ağlarının en iyi sonucu verdiğini, hisse düzeyinde aylık örneklem dışı R² değerinin %0,33-%0,40 aralığında kaldığını bildirdi. Bu düzey, öngörülebilirliğin küçük olmasının beklendiğini gösterir. Ke vd. (2017), bu çalışmada kullanılan LightGBM algoritmasını tanıttı.

**Hisse düzeyinde yön tahmini.** Fischer ve Krauss (2017), 1992-2015 döneminde S&P 500 hisselerinin ertesi gün medyan getiriyi aşıp aşmayacağını tahmin etti. En yüksek ve en düşük olasılıklı onar hissede LSTM doğruluğu %54,3, iki yüzer hissede %51,4 oldu. 2010 sonrasında LSTM, işlem maliyetinden sonra sermayeyi yaklaşık olarak korudu; rassal orman kaybettirdi.

**Çoklu deneme sorunu.** Bailey vd. (2014), deneme sayısı bildirilmeyen bir geçmiş testte aşırı uyum riskinin değerlendirilemeyeceğini belirtti. Harvey vd. (2014), çok sayıda denemeyi hesaba katmak için yeni bulgularda 2 yerine 3'ün üstünde t değeri önerdi. Bu nedenle bu çalışmada başarısız denemeler de raporlandı.

**BIST çalışmaları.** Kılıç vd. (2014), 2002-2013 haftalık verisiyle BIST 100 yönünü yapay sinir ağlarıyla tahmin etti; test örnekleminde %65,7-%67,8 doğruluk bildirdi. Eğitim ve test gözlemleri zamana göre değil rastgele ayrıldı. Büyükkör ve Doğan (2024), BIST 100 yönünü teknik göstergeler ve ağaç topluluklarıyla tahmin etti ve %89,7-%90,4 doğruluk bildirdi; göstergeler, üstel düzgünleştirme uygulanmış fiyatlardan hesaplandı.

**Tablo 1. İncelenen eserler ve bu çalışmadan farkları**

| Eser | Veri | Yöntem | Sonuç | Bu çalışmadan farkı |
|---|---|---|---|---|
| Özdemir (2022) | BIST 100, 2011-2021, günlük/haftalık/aylık | Runs, varyans oranı, birim kök testleri | Zayıf formda etkin | Tahmin modeli yok; endeks düzeyi |
| Hailu ve Vural (2020) | 6 banka hissesi ve 2 endeks, 2010-2019, haftalık | Otokorelasyon, runs, birim kök | Testler çelişiyor | Tek sektör; tahmin modeli yok |
| Gu vd. (2020) | Yaklaşık 30.000 ABD hissesi, 1957-2016, aylık | Doğrusal modeller, ağaçlar, sinir ağları | Aylık R² %0,33-%0,40 (ağaç ve sinir ağı) | ABD; getiri büyüklüğü tahmini; canlı test yok |
| Fischer ve Krauss (2017) | S&P 500 hisseleri, 1992-2015, günlük | LSTM, rassal orman, derin ağ, lojistik regresyon | Uç onar hissede doğruluk %54,3 (LSTM) | ABD; ertesi gün medyana göre yön; canlı test yok |
| Ke vd. (2017) | Genel veri kümeleri | LightGBM algoritması | Benzer doğrulukla daha hızlı eğitim | Finansal uygulama değil |
| Kılıç vd. (2014) | BIST 100, 2002-2013, haftalık | Yapay sinir ağı | Test doğruluğu %65,7-%67,8 | Endeks; rastgele ayrım; canlı test yok |
| Büyükkör ve Doğan (2024) | BIST 100, üç yıl, günlük | Rassal orman, XGBoost, CatBoost | Doğruluk %89,7-%90,4 | Endeks; düzgünleştirilmiş girdi; canlı test yok |

## 4. Veri ve Yöntem

### 4.1 Veri kaynakları ve hisse seçimi

- **Fiyat:** Yahoo Finance (yfinance), günlük açılış, yüksek, düşük, kapanış ve hacim; 2015-01-01'den itibaren. Getiriler bölünme ve temettüye göre düzeltilmiş fiyatla hesaplandı.
- **Endeks ve kur:** XU100 ve USD/TRY, aynı kaynak. XU100 temettü içermez.
- **Haber:** KAP bildirimleri; kâr payı, finansal rapor, ihale, sermaye artırımı ve kredi notu bildirimleri sabit kurallarla olumlu, olumsuz veya nötr etiketlendi. Arşiv 2020'de başlar. Geçmiş bildirimler, Ozan Mart'ın açık kaynak kap paketiyle (https://github.com/ozanmart/kap, MIT lisansı) toplandı; canlı bildirimler projenin kendi koduyla alınır.
- **Bilanço:** İş Yatırım mali tabloları ve KAP yayın zamanları.
- **Makro:** Türkiye Cumhuriyet Merkez Bankası Elektronik Veri Dağıtım Sistemi (EVDS); TÜFE yalnız reel büyüme hesaplarında kullanıldı.
- **Hisseler:** 25.11.2026 tarihli BIST 100 listesi. Eğitim ve geçmiş testte en az beş yıllık geçmişi olan 81 hisse, canlı testte listedeki 100 hisse kullanıldı.

### 4.2 Temizleme

Hacmi sıfır olan günler tatil sayılarak çıkarıldı. 30.12.2026'dan itibaren bunun bir istisnası var: kaynak, günlük hacim 2^31 lotu aşınca sıfır verdiği için, yakın günlerde hacmi çok yüksek olan bir hissede fiyat gün içinde oynamışsa gün korunur ve hacim yerine bu alt sınır yazılır. Endeksin hacmi geç geldiği için son günü istisna tutuldu. Tamamlanmamış gün içi çubuklar kullanılmadı. Kaynağın kaydetmediği on sermaye olayı elle düzeltildi. Bu oranlar önce fiyattan tahmin edildi; 30.12.2026'da KAP bildirimleri ve borsanın teorik fiyat yöntemiyle doğrulanıp resmî değerleriyle değiştirildi. Tahmini oranlar resmî oranlardan %0,5-%5,9 farklıydı. Aynı gün yapılan taramada bulunan beş olay daha (HEKTS 2022, KCAER 2024, KATMR 2025, CANTE 2026, ENTRA 2026) resmî oranlarıyla eklendi. Tablo 3, Tablo 4 ve Şekil 1 30.12.2026'da düzeltilmiş veriyle yeniden hesaplandı (6.1). Dondurulmuş canlı modellerin eğitimi, öğrenen kopyaların geçmiş denemesi (Tablo 7) ve önceki denemeler düzeltmelerden önceki veriye dayanır. Borsanın işlemlerini iptal ettiği 08.02.2023 günü 30.12.2026'da veriden çıkarıldı ve Tablo 3, Tablo 4 ile Şekil 1 aynı gün bir kez daha hesaplandı (6.1). Bir hissenin tahmine girmesi için 60 günlük geçmişi olması arandı.

### 4.3 Hedef değişken

Tahmin *t* günü kapanışından sonra yapıldı. Giriş *t+1* açılışında, çıkış *t+6* açılışında varsayıldı:

r(i,t) = A(i,t+6) / A(i,t+1) − 1, y(i,t) = 1 eğer r(i,t) > 0, değilse 0

Burada A düzeltilmiş açılış fiyatıdır. Getiriler Türk lirası cinsindendir.

### 4.4 Özellikler ve modeller

**Tablo 2. Modeller**

| Model | Özellikler | Özellik sayısı | Eğitim başlangıcı | Eğitim sonu | Eğitim satırı |
|---|---|---|---|---|---|
| v1 | Fiyat ve hacim göstergeleri | 14 | 2015 | 16.11.2026 | 229.392 |
| v2 | v1 + mum özellikleri | 32 | 2015 | 16.11.2026 | 229.392 |
| v3 | v2 + grafik formasyonları + KAP haberleri | 52 | 01.04.2020 | 16.11.2026 | 133.301 |
| v4 | v3 + bilanço ve değerleme | 63 | 01.04.2020 | 16.11.2026 | 133.301 |

v3 ve v4'ün eğitimi haber arşivinin başlangıcı nedeniyle 2020'den başlatıldı. Bu nedenle v1-v2 ile v3-v4 arasındaki fark yalnız özelliklerden değil, eğitim döneminden de kaynaklanabilir. Özelliklerin tanımı Ek A'da verildi.

Her model iki basamaklıdır. Önce bütün hisselerle ortak bir LightGBM sınıflandırıcısı eğitildi; ardından en az 750 gözlemi olan her hisse için aynı model 40 ağaçla devam ettirildi. Ayarlar Ek B'dedir ve bütün modellerde aynıdır.

### 4.5 Doğrulama ve veri sızıntısı önlemleri

- **İleriye yürüyen doğrulama:** Model her test yılının başında yalnız o güne kadarki veriyle yeniden eğitildi.
- **Ayıklama (purging):** Hedefi test dönemine taşan eğitim satırları çıkarıldı.
- **Haber ve bilanço zamanı:** 19:35'ten sonra yayımlanan bilgi ertesi işlem gününde kullanıldı. Bilanço rakamları dönem sonundan değil, KAP'ta yayımlandığı andan itibaren kullanıldı.
- **Formasyonlar:** Tepe ve dipler ancak beş gün sonra kesinleşmiş sayıldı.

### 4.6 Ölçütler ve istatistik

- **Doğruluk:** Olasılığı 0,50'nin üstündeki tahmin "yükselir" sayıldı.
- **Karşılaştırma kuralları:** "Hep yükselir" ve "hep düşer".
- **Günlük AUC:** Aynı gün yükselen bir hisseye düşenden yüksek olasılık verilme oranı; günlerin ortalaması alındı. 0,50 rastgele sıralamaya karşılık gelir. Hisse seçimini piyasa yönünden ayırdığı için ana ölçüt olarak kullanıldı.
- **Güçlü al:** Olasılığı 0,60'ın üstündeki tahminler.
- **Güven aralığı:** Geçmiş testte yıl içinde 10 günlük dairesel blok bootstrap (5.000 tekrar); canlı testte 5 günlük bloklar. Canlı testte aralık en az 10 biten günle hesaplandı, 30 günden önce yorumlanmadı. Blok bootstrap yaklaşımı Künsch'e (1989) dayanır; burada blokların dönemin sonundan başına sardığı dairesel biçimi kullanıldı.
- **Maliyet:** Canlı testte al-sat toplamı %0,30.
- **Uç grup farkı (keşif amaçlı):** Her gün en yüksek olasılıklı 10 hissenin ortalama 5 günlük getirisinden en düşük olasılıklı 10 hisseninki çıkarıldı; günlerin ortalaması verildi. Ölçü 30.12.2026'da, ilk canlı sonuçlar görüldükten sonra eklendi. Bu yüzden önceden belirlenmiş bir ölçüt değildir ve model seçiminde kullanılmaz. Maliyet dahil değildir; ardışık günlerin dönemleri örtüşür.

### 4.7 Canlı test kuralları

Modeller donduruldu; dosyalarının SHA-256 parmak izi herkese açık depoda kayıtlıdır ve parmak izi uyuşmazsa tahmin üretilmez. Tahminler en geç ertesi işlem günü 09:55'e kadar kaydedildi. Her günün dosyası bir önceki günün parmak iziyle zincirlendi; böylece geçmiş bir kaydın sonradan değiştirilmesi saptanabilir. Kaçırılan günler sonradan doldurulmadı.

## 5. Gelişim Süreci

### 5.1 İlk modeller ve özellik seçimi (25.11.2026)

Piyasa geneli değişkenler de içeren 21 özellikle LightGBM doğruluğu %47,8, AUC 0,476 bulundu. Modelin hisse seçmek yerine piyasa zamanlaması öğrendiği ve 2022'de bozulduğu saptandı. Piyasa geneli değişkenler çıkarılınca doğruluk %52,1'e, AUC 0,516'ya yükseldi. **Karar:** Yalnız hisseye özgü özellikler kullanıldı. Bu ilk denemelerde test dönemi 2019-2026 idi ve "hep yükselir" kuralı %54,4 doğruluk verdi.

### 5.2 Portföy denemesi (25.11.2026)

Modelin seçtiği on hisselik portföy yılda %34,9 getirdi; eşit ağırlıklı 81 hisse %56,2, rastgele on hisse %37,7 getirdi (2019-2026, maliyet işlem başına %0,15). **Karar:** Doğruluk yerine aynı gün içindeki sıralama ana ölçüt yapıldı.

### 5.3 Mum ve formasyon özellikleri (14.12.2026)

Ölçüt önceden yazıldı: iki özellik kümesi birlikte eklendiğinde günlük AUC farkının alt sınırı sıfırın üstünde olmalıydı. Fark +0,14 [−0,18; +0,47] bulundu; ölçüt sağlanmadı. Keşif amaçlı bakılan yalnız mum özellikleri +0,25 [+0,06; +0,44] verdi. **Karar:** Mumlu model v2 olarak, katkısı kesinleşmiş sayılmadan canlı teste alındı.

### 5.4 Haber özellikleri (14.12.2026)

Kural ve dil modeli etiketlerinin günlük AUC katkısı +0,08 [−0,26; +0,43] bulundu; ölçüt sağlanmadı. **Karar:** Katkı gösterilmemesine rağmen, davranışını canlıda görmek için kural etiketlerini kullanan v3 başlatıldı.

### 5.5 Bilanço özellikleri (15-19.12.2026)

Bilanço bilgisinin v3'e katkısı ilk denemede −0,22 [−1,01; +0,54], tam yayın tarihleriyle yapılan tekrarda −0,05 [−0,75; +0,66] bulundu. **Karar:** Önce canlıya alınmaması, ardından karşılaştırma amacıyla v4 olarak paralel izlenmesi kararlaştırıldı.

### 5.6 Öğrenen kopyalar (25-30.12.2026)

Dört modelin kopyalarının günlük, haftalık, iki haftalık ve aylık yeniden eğitilmesi, önceden yazılmış ölçütle sınandı. İlk tasarımda aynı sıklıktaki dört model bütün hatalarını paylaştı; tamamlanan üç sıklıkta donmuş modele göre günlük AUC farkı aylık +0,10 [−0,26; +0,47], iki haftalık +0,12 [−0,26; +0,51] ve haftalık +0,02 [−0,36; +0,39] oldu; iyileşme gösterilemedi. 29.12.2026'da paylaşım kuralı değiştirildi: her model yalnız kendi kullandığı bilgi alanıyla ilgili sonuçlardan öğrenmektedir. Bu değişiklik ilk tasarımın sonuçları görüldükten sonra yapıldı.

30.12.2026'da tamamlanan alan bazlı tasarımda dört modelin ortalama günlük AUC farkı (×100; %95 aralık) günlük +0,18 [−0,22; +0,57], haftalık +0,20 [−0,17; +0,57], iki haftalık +0,24 [−0,13; +0,61] ve aylık +0,18 [−0,16; +0,54] oldu. Önceden belirlenen ölçüt (11 karşılaştırma için %99,55 aralığın alt ucunun sıfırı aşması) hiçbir sıklıkta sağlanmadı. Derssiz yeniden eğitime göre farklar +0,04 ile +0,09 arasında kaldı ve aralıkları sıfırı içerdi. İlk tasarıma göre farklar aylık +0,08 [−0,05; +0,20], iki haftalık +0,11 [−0,01; +0,24] ve haftalık +0,18 [+0,05; +0,30] oldu; günlük sıklık ilk tasarımda denenmedi. Haftalık farkın %95 aralığı sıfırın üstünde kaldı, ancak %99,55 aralığı [−0,00; +0,37] sıfırı içerdi. Dört modelin ortalama doğruluğu (%52,15-%52,29; donmuş %52,31) ve güçlü al isabeti (%55,22-%56,00; donmuş %56,11) de hiçbir sıklıkta donmuş modelleri geçmedi (Tablo 7). Kopyalar dondurulmuş modellerin yerine geçmedi; 30.12.2026'da ayrı kayıt zincirleriyle canlı denemeye alındı.

### 5.7 Günlük gelişim kaydı

<!-- CANLI:gelisim -->
| Tarih | Çalışma | Ayrıntı |
|---|---|---|
| 29.12.2026 | Öğrenen kopyalarda alan bazlı ders paylaşımı | [günlük](akademik-gunluk/2026-12-29.md) |
| 29.12.2026 | Akademik günlük ve akademik rapor | [günlük](akademik-gunluk/2026-12-29.md) |
| 29.12.2026 | Enflasyon ve faiz verisinin günlük yenilenmesi | [günlük](akademik-gunluk/2026-12-29.md) |
| 30.12.2026 | Alan bazlı öğrenen kopyaların geçmiş denemesi tamamlandı | [günlük](akademik-gunluk/2026-12-30.md) |
| 30.12.2026 | Öğrenen kopyaların bulutta otomatik eğitilmesi (deneme) | [günlük](akademik-gunluk/2026-12-30.md) |
| 30.12.2026 | Akademik raporda eksik ve olumsuz sonuçların tamamlanması | [günlük](akademik-gunluk/2026-12-30.md) |
| 30.12.2026 | Sermaye düzeltme oranlarının resmî kaynakla doğrulanması | [günlük](akademik-gunluk/2026-12-30.md) |
| 30.12.2026 | Taramada bulunan şüpheli günlerin doğrulanması | [günlük](akademik-gunluk/2026-12-30.md) |
| 30.12.2026 | Yüksek hacimli günlerin tatil sanılıp silinmesi | [günlük](akademik-gunluk/2026-12-30.md) |
| 30.12.2026 | Kaynağın sonradan göndermediği günün korunması | [günlük](akademik-gunluk/2026-12-30.md) |
| 30.12.2026 | Geçmiş testin düzeltilmiş veriyle tekrarlanması | [günlük](akademik-gunluk/2026-12-30.md) |
| 30.12.2026 | Günlük rapora karşılaştırma ölçülerinin eklenmesi | [günlük](akademik-gunluk/2026-12-30.md) |
| 30.12.2026 | Kullanılan açık kaynak pakete atıf eklenmesi | [günlük](akademik-gunluk/2026-12-30.md) |
| 30.12.2026 | Makaledeki eksik kaynakların tamamlanması | [günlük](akademik-gunluk/2026-12-30.md) |
| 30.12.2026 | İşlemleri iptal edilen günün veriden çıkarılması | [günlük](akademik-gunluk/2026-12-30.md) |
| 30.12.2026 | Geçmiş testin 8 Şubat 2023 çıkarılarak tekrarlanması | [günlük](akademik-gunluk/2026-12-30.md) |
| 30.12.2026 | Makaledeki tutarsızlıkların giderilmesi | [günlük](akademik-gunluk/2026-12-30.md) |
| 01.01.2027 | Özet, tartışma ve sınırlılıkların gözden geçirilmesi | [günlük](akademik-gunluk/2027-01-01.md) |
<!-- /CANLI:gelisim -->

## 6. Bulgular

### 6.1 Geçmiş test

**Tablo 3. Geçmiş test sonuçları (04.01.2021-01.12.2026, 81 hisse, <!--g:gun-->1.478<!--/--> gün, model başına <!--g:tahmin-->119.425<!--/--> tahmin)**

| Model | Doğruluk % | "Hep yükselir"e fark (puan) | Günlük AUC ×100 | Güçlü al sayısı | Güçlü al isabeti % | Güçlü al ort. 5g getiri % |
|---|---|---|---|---|---|---|
| v1 | <!--g:v1.dogruluk-->52,65<!--/--> [<!--g:v1.dogruluk_ga.0-->50,88<!--/-->; <!--g:v1.dogruluk_ga.1-->54,41<!--/-->] | <!--g:v1.fark-->-0,34<!--/--> [<!--g:v1.fark_ga.0-->-1,93<!--/-->; <!--g:v1.fark_ga.1-->1,24<!--/-->] | <!--g:v1.auc-->52,03<!--/--> [<!--g:v1.auc_ga.0-->51,11<!--/-->; <!--g:v1.auc_ga.1-->52,96<!--/-->] | <!--g:v1.guclu_sayi-->18.177<!--/--> | <!--g:v1.guclu_isabet-->58,06<!--/--> | <!--g:v1.guclu_getiri-->1,61<!--/--> |
| v2 | <!--g:v2.dogruluk-->52,82<!--/--> [<!--g:v2.dogruluk_ga.0-->51,08<!--/-->; <!--g:v2.dogruluk_ga.1-->54,60<!--/-->] | <!--g:v2.fark-->-0,17<!--/--> [<!--g:v2.fark_ga.0-->-1,63<!--/-->; <!--g:v2.fark_ga.1-->1,29<!--/-->] | <!--g:v2.auc-->52,31<!--/--> [<!--g:v2.auc_ga.0-->51,44<!--/-->; <!--g:v2.auc_ga.1-->53,19<!--/-->] | <!--g:v2.guclu_sayi-->17.326<!--/--> | <!--g:v2.guclu_isabet-->58,50<!--/--> | <!--g:v2.guclu_getiri-->1,68<!--/--> |
| v3 | <!--g:v3.dogruluk-->51,75<!--/--> [<!--g:v3.dogruluk_ga.0-->49,86<!--/-->; <!--g:v3.dogruluk_ga.1-->53,67<!--/-->] | <!--g:v3.fark-->-1,24<!--/--> [<!--g:v3.fark_ga.0-->-2,56<!--/-->; <!--g:v3.fark_ga.1-->0,04<!--/-->] | <!--g:v3.auc-->52,12<!--/--> [<!--g:v3.auc_ga.0-->51,24<!--/-->; <!--g:v3.auc_ga.1-->53,04<!--/-->] | <!--g:v3.guclu_sayi-->40.835<!--/--> | <!--g:v3.guclu_isabet-->54,38<!--/--> | <!--g:v3.guclu_getiri-->1,06<!--/--> |
| v4 | <!--g:v4.dogruluk-->51,70<!--/--> [<!--g:v4.dogruluk_ga.0-->49,96<!--/-->; <!--g:v4.dogruluk_ga.1-->53,53<!--/-->] | <!--g:v4.fark-->-1,29<!--/--> [<!--g:v4.fark_ga.0-->-2,92<!--/-->; <!--g:v4.fark_ga.1-->0,28<!--/-->] | <!--g:v4.auc-->52,04<!--/--> [<!--g:v4.auc_ga.0-->51,13<!--/-->; <!--g:v4.auc_ga.1-->52,99<!--/-->] | <!--g:v4.guclu_sayi-->43.021<!--/--> | <!--g:v4.guclu_isabet-->53,47<!--/--> | <!--g:v4.guclu_getiri-->0,91<!--/--> |

"Hep yükselir" kuralının doğruluğu %<!--g:hep_yukselir-->53,0<!--/-->, bütün hisselerin ortalama beş günlük getirisi %<!--g:ort_getiri-->0,88<!--/--> idi. Köşeli parantezler %95 güven aralığıdır. Getiriler maliyet öncesidir.

**Veri düzeltmesinin etkisi.** Geçmiş test, 4.2'deki veri düzeltmelerinden sonra 30.12.2026'da aynı yöntemle bir kez tekrarlandı; amaç model seçimi değil, düzeltmenin etkisini ölçmekti. Doğruluk dört modelde de 0,03-0,12 puan azaldı. Günlük AUC farkı (×100; %95 aralık) v1 için +0,00 [−0,12; +0,13], v2 için −0,01 [−0,17; +0,14], v3 için −0,04 [−0,22; +0,14] ve v4 için −0,03 [−0,26; +0,19] oldu. Ortak tahminlerin %5,0-%5,9'unda tahmin yönü değişti. Önceki sayılar `akademik-ekler/gecmis-test-2026-12-29-eski-veri.json` dosyasında saklandı.

**İptal edilen günün çıkarılmasının etkisi.** 08.02.2023 günü çıkarıldıktan sonra geçmiş test, plan sonuç görülmeden yazılarak bir kez daha tekrarlandı; Tablo 3 ve Tablo 4 bu hesabı gösterir. Doğruluk v1'de 0,06, v3'te 0,06 ve v4'te 0,03 puan azaldı, v2'de 0,02 puan arttı. Günlük AUC farkı (×100; %95 aralık) v1 için +0,02 [−0,13; +0,17], v2 için −0,01 [−0,16; +0,14], v3 için −0,02 [−0,18; +0,13] ve v4 için −0,17 [−0,33; +0,00] oldu. Farklar, iki hesapta da AUC'si bulunan 1.476 ortak günden hesaplandı. Önceki v4 ortalaması silinen 08.02.2023 gününü de (AUC ×100: 32,5) içerdiği için iki tablonun farkı −0,15, ortak günlerin farkı −0,17'dir. Ortak tahminlerin %3,6-%4,2'sinde tahmin yönü değişti. Önceki sayılar `akademik-ekler/gecmis-test-2026-12-30-8-subat-dahil.json` dosyasındadır. Duyarlılık hesabında, ikinci kaynaktan ayrılan 931 kapanış da o kaynaktan alındı. Bu durumda günlük AUC ×100 v1-v4 için sırasıyla 52,06; 52,36; 52,24 ve 52,01, doğruluk %52,74; %52,87; %51,85 ve %51,61 oldu. "Hep yükselir" kuralına üstünlük bu hesapta da gösterilemedi. Duyarlılık sayıları `akademik-ekler/gecmis-test-2026-12-30-duyarlilik-kapanis.json` dosyasındadır.

**Tablo 4. Yıllara göre günlük AUC ×100**

| Model | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|
| v1 | <!--g:v1.auc_yil.2021-->50,75<!--/--> | <!--g:v1.auc_yil.2022-->52,70<!--/--> | <!--g:v1.auc_yil.2023-->53,51<!--/--> | <!--g:v1.auc_yil.2024-->51,98<!--/--> | <!--g:v1.auc_yil.2025-->51,57<!--/--> | <!--g:v1.auc_yil.2026-->51,62<!--/--> |
| v2 | <!--g:v2.auc_yil.2021-->51,23<!--/--> | <!--g:v2.auc_yil.2022-->52,95<!--/--> | <!--g:v2.auc_yil.2023-->53,79<!--/--> | <!--g:v2.auc_yil.2024-->51,94<!--/--> | <!--g:v2.auc_yil.2025-->52,16<!--/--> | <!--g:v2.auc_yil.2026-->51,72<!--/--> |
| v3 | <!--g:v3.auc_yil.2021-->49,67<!--/--> | <!--g:v3.auc_yil.2022-->52,77<!--/--> | <!--g:v3.auc_yil.2023-->55,09<!--/--> | <!--g:v3.auc_yil.2024-->52,12<!--/--> | <!--g:v3.auc_yil.2025-->51,31<!--/--> | <!--g:v3.auc_yil.2026-->51,74<!--/--> |
| v4 | <!--g:v4.auc_yil.2021-->49,70<!--/--> | <!--g:v4.auc_yil.2022-->53,19<!--/--> | <!--g:v4.auc_yil.2023-->53,33<!--/--> | <!--g:v4.auc_yil.2024-->51,69<!--/--> | <!--g:v4.auc_yil.2025-->51,19<!--/--> | <!--g:v4.auc_yil.2026-->53,24<!--/--> |

![Şekil 1](akademik-ekler/sekil1.png)

**Şekil 1. Yıllara göre günlük AUC ×100, geçmiş test (n = <!--g:gun-->1.478<!--/--> gün). Kesikli çizgi rastgele sıralamayı gösterir.**

### 6.2 Canlı test

**Tablo 5 ve Tablo 6. Canlı test: bütün biten günler ve yalnız ortak biten günler** (son güncelleme <!--c:tarih-->31.12.2026<!--/-->)

<!-- CANLI:tablo -->
Testin başından bugüne, sonucu belli olan bütün tahminler:

| Model | Biten gün | Tahmin | Doğruluk | Hep yükselir | Hep düşer | Günlük AUC | Güçlü al | Güçlü al isabeti | Güçlü al ort. 5g getiri | Maliyet sonrası (%0,30) | Tüm hisseler ort. | XU100 | AUC %95 aralığı |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| v1 | 14 | 1.399 | %52,9 | %48,1 | %51,9 | 0,562 | 66 | %59,1 | +0,37% | +0,07% | +0,13% | +1,46% | [0,539; 0,584] (az gün: 14) |
| v2 | 8 | 800 | %54,2 | %49,8 | %50,2 | 0,590 | 12 | %50,0 | +1,05% | +0,75% | +0,38% | +1,99% | yok (8 biten gün, en az 10 gerekir) |
| v3 | 8 | 800 | %55,5 | %49,8 | %50,2 | 0,600 | 50 | %74,0 | +2,93% | +2,63% | +0,38% | +1,99% | yok (8 biten gün, en az 10 gerekir) |
| v4 | 3 | 300 | %53,3 | %70,3 | %29,7 | 0,617 | 18 | %83,3 | +3,17% | +2,87% | +3,22% | +3,17% | yok (3 biten gün, en az 10 gerekir) |

Aralık: günlük AUC ortalaması için 5 günlük dairesel blok bootstrap, 5.000 tekrar. 30 günden az veriyle aralık gerçek belirsizliği olduğundan dar gösterir; bu durumda yorumda kullanılmaz.

Yalnız ortak biten günler (adil karşılaştırma):

| Karşılaştırma | Model | Ortak gün | Doğruluk | Hep yükselir | Günlük AUC | Güçlü al isabeti (sayı) | Güçlü al getirisi, maliyet sonrası |
|---|---|---|---|---|---|---|---|
| v1-v4 | v1 | 3 | %58,7 | %70,3 | 0,588 | %75,0 (4) | +3,88% |
| v1-v4 | v2 | 3 | %54,0 | %70,3 | 0,594 | %75,0 (4) | +4,25% |
| v1-v4 | v3 | 3 | %60,0 | %70,3 | 0,576 | %86,7 (15) | +5,16% |
| v1-v4 | v4 | 3 | %53,3 | %70,3 | 0,617 | %83,3 (18) | +2,87% |
| v1-v3 | v1 | 8 | %55,5 | %49,8 | 0,583 | %64,7 (17) | -0,27% |
| v1-v3 | v2 | 8 | %54,2 | %49,8 | 0,590 | %50,0 (12) | +0,75% |
| v1-v3 | v3 | 8 | %55,5 | %49,8 | 0,600 | %74,0 (50) | +2,63% |

En yüksek ve en düşük olasılıklı 10 hissenin 5 günlük ortalama getirisi (keşif amaçlı):

| Model | Biten gün | En yüksek 10 | En düşük 10 | Fark | Farkın artı olduğu gün |
|---|---|---|---|---|---|
| v1 | 14 | +0,43% | -2,30% | +2,72% | 12 |
| v2 | 8 | +0,40% | -2,34% | +2,74% | 7 |
| v3 | 8 | +1,66% | -2,48% | +4,14% | 7 |
| v4 | 3 | +2,16% | +1,64% | +0,52% | 3 |

Bu ölçü 30.12.2026'da, ilk canlı sonuçlar görüldükten sonra eklendi. Maliyet dahil değildir ve ardışık günlerin dönemleri örtüşür; model seçiminde kullanılmaz.
<!-- /CANLI:tablo -->

<!-- CANLI:kural -->
31.12.2026 itibarıyla doğruluk v1, v2 ve v3 için "hep yükselir" kuralının üstünde, "hep düşer" kuralının üstünde; v4 için "hep yükselir" kuralının altında, "hep düşer" kuralının üstünde kaldı. Biten günlerde basit kuralların iyi olanı v1, v2 ve v3 için "hep düşer"; v4 için "hep yükselir" idi.
<!-- /CANLI:kural -->

### 6.3 Öğrenen kopyalar (geçmiş test)

**Tablo 7. Alan bazlı öğrenen kopyalar ile dondurulmuş modeller (2021-2026, model başına 119.346 tahmin)**

| Eğitim sıklığı | v1 AUC | v2 AUC | v3 AUC | v4 AUC | Ortalama AUC | Doğruluk % | Güçlü al isabeti % |
|---|---|---|---|---|---|---|---|
| Donmuş | 52,01 | 52,32 | 52,17 | 52,23 | 52,18 | 52,31 | 56,11 |
| Günlük | 52,01 | 52,26 | 52,38 | 52,79 | 52,36 | 52,24 | 56,00 |
| Haftalık | 52,04 | 52,32 | 52,34 | 52,81 | 52,38 | 52,29 | 55,94 |
| İki haftalık | 52,18 | 52,41 | 52,23 | 52,84 | 52,42 | 52,15 | 55,22 |
| Aylık | 52,21 | 52,38 | 52,19 | 52,67 | 52,36 | 52,15 | 55,87 |

AUC değerleri günlük AUC ×100'dür; son üç sütun dört modelin ortalamasıdır. Bu tablo veri düzeltmelerinden önceki veriyle hesaplandı ve tekrarlanmadı; bu nedenle "Donmuş" satırı Tablo 3'ten az farklıdır. Kopyaların ortalama doğruluğu ve güçlü al isabeti hiçbir sıklıkta donmuş modelleri geçmedi. Ortalama AUC en yüksek iki haftalık eğitimde bulundu; günlüğe göre farkı +0,06 [−0,08; +0,19], haftalığa göre +0,04 [−0,07; +0,14], aylığa göre +0,05 [−0,11; +0,22] idi.

v4 kopyalarının donmuş v4'e göre AUC farkı günlük +0,56 [−0,12; +1,21], haftalık +0,59 [−0,06; +1,22], iki haftalık +0,61 [−0,06; +1,29] ve aylık +0,44 [−0,14; +1,03] oldu. Bu model bazlı karşılaştırma önceden planlanmamıştı.

## 7. Tartışma

**AS1.** Geçmiş testte dört modelin de doğruluk farkının güven aralığı sıfırı içerdi; "hep yükselir" kuralına üstünlük gösterilemedi. H1 desteklenmedi.

**AS2.** Geçmiş testte dört modelin günlük AUC aralığı 50'nin üstünde kaldı. Bu, H2 ile uyumlu zayıf bir sıralama bilgisine işaret eder. Aralıklar aynı veride birçok modelin denenmiş olmasını hesaba katmaz; bu nedenle bulgu ön bulgu olarak değerlendirilmelidir.

**AS3.** v2, v3 ve v4'ün günlük AUC değerleri v1'e yakın bulundu ve önceden ölçüt yazılan denemelerde (mum ile formasyon, haber) ölçüt sağlanmadı. H3, önceden yazılan ölçütlerle desteklenmedi. Keşif amaçlı karşılaştırmada v2'nin v1'e göre günlük AUC farkı (×100; %95 aralık) +0,28 [+0,03; +0,52] bulundu; v3 (+0,09 [−0,74; +0,95]) ve v4 (+0,02 [−0,88; +0,94]) için aralıklar sıfırı içerdi. Bu karşılaştırma önceden planlanmadı ve çoklu deneme için düzeltilmedi. Mum bilgisinin küçük bir katkısı olabilir, ancak doğrulanmadı. Formasyon, haber ve bilanço için sonuç, bilginin değersiz olduğunu değil, katkısının bu örneklemde ayırt edilemediğini gösterir.

**AS4.** Canlı dönem henüz kısadır. Tablo 5 ve 6'daki sayılar bu soruyu yanıtlamak için yeterli değildir.

<!-- CANLI:as4 -->
31.12.2026 itibarıyla doğruluk, yalnız v1, v2 ve v3 için iki basit kuralın iyi olanını geçti.
<!-- /CANLI:as4 -->

Bu karşılaştırma az sayıda ve örtüşen güne dayanır. 30.12.2026'da hiçbir model iki kuralın iyi olanını geçmezken, 31.12.2026'da bir günün eklenmesiyle üç model geçti. Bu nedenle bulgu olarak yorumlanmaz.

**AS5.** Yeniden eğitimin ve geçmiş sonuçlara ağırlık verilmesinin iyileşme sağladığı gösterilemedi; donmuş modele göre bütün farkların %95 aralığı sıfırı içerdi. Alan bazlı paylaşım haftalık sıklıkta ilk tasarımdan daha iyi göründü, ancak bu fark sıkı aralıkta ayırt edilemedi. Eğitim sıklıkları arasında da ayırt edilebilir bir fark bulunmadı. v4'teki artış diğer modellerden büyük göründü, ancak bu karşılaştırma önceden planlanmamıştı ve aralıkları sıfırı içerdi (6.3). Kopyaların doğruluğu ve güçlü al isabeti donmuş modelleri geçmedi.

**Literatürle karşılaştırma.** Zayıf öngörülebilirlik, hisse getirilerinde düşük açıklama gücü bildiren Gu vd. (2020) ile ve endeks düzeyinde rassal yürüyüşü reddetmeyen Özdemir (2022) ile uyumludur. Kılıç vd. (2014) ile Büyükkör ve Doğan (2024) belirgin biçimde yüksek doğruluk bildirdi. Hedefin endeks olması, gözlemlerin rastgele ayrılması veya fiyatların önceden düzgünleştirilmesi bu farkı açıklayabilir; bu olasılıklar burada sınanmadı.

**Alternatif açıklamalar.** Güçlü al sinyallerinin ortalamanın üstündeki getirisi, hisse seçiminden değil, sinyallerin piyasanın yükseldiği günlerde yoğunlaşmasından kaynaklanabilir. Keşif amaçlı hesapta donmuş modellerin güçlü al getirisi, aynı günkü 81 hissenin ortalamasından yalnız 0,03 puan yüksekti (dört modelin ortalaması, düzeltilmiş veri, maliyet öncesi). 5.2'deki portföy sonucu da bu açıklamayla uyumludur.

**Ekonomik anlam.** Portföy denemesinde model (yıllık %34,9) hem eşit ağırlıklı portföyün (%56,2) hem de rastgele seçilen on hissenin (%37,7) gerisinde kaldı. Gözlenen sıralama gücünün işlem maliyetinden sonra kazanca dönüştüğü gösterilemedi.

## 8. Sınırlılıklar

- **Hayatta kalma yanlılığı:** Hisseler bugünkü BIST 100 listesinden seçildi; endeksten veya borsadan çıkan şirketler yer almadı. Geçmiş sonuçlar olduğundan iyi görünebilir.
- **Veri kalitesi, sermaye olayları:** Ücretsiz fiyat kaynağı sermaye artırımlarını ve bölünmeleri eksik ya da yanlış oranla kaydedebilir. On düzeltme oranı resmî bildirimlerle doğrulandı, taramada bulunan beş olay daha eklendi. Bu değişiklikler hisse-gün satırlarının %0,95'ini etkiler ve on altı satırda hedefin yönünü değiştirir. Tarama yalnızca Ağustos 2020 sonrasındaki %10,8'i aşan günlük değişimleri kapsadı; daha küçük hatalar kalmış olabilir.
- **Veri kalitesi, iptal edilen ve eksik günler:** Deprem nedeniyle işlemleri iptal edilen 08.02.2023 günü 81 hissede gerçek işlem günü gibi duruyordu; 486 satırın beş günlük getirisini bozuyor, 119 satırda hedefin yönünü değiştiriyordu. 30.12.2026'da veriden çıkarıldı. Kaynak, günlük hacim yaklaşık 2,15 milyar lotu (2^31) aşınca hacmi sıfır verdiği için bazı günler de tatil sayılıp silinmişti: SASA'da 2025-2026 dönemindeki 500 işlem gününün 156'sı, PAHOL'da altı, CANTE'de iki, TSKB ve YKBNK'de birer gün. 30.12.2026'dan itibaren bu günler korunur ve hacim yerine bilinen alt sınır yazılır; gerçek hacim bu değerden büyüktür. 09.04.2024 yarım günü 91, 11.03.2020 günü 67 hissede hâlâ eksiktir.
- **Veri kalitesi, kapanış farkları:** 98 hissenin günlük kapanışları Ocak 2020'den itibaren ikinci kaynakla (İş Yatırım) karşılaştırıldı. 2021'den sonra 931 hisse-günde kapanış ikinci kaynaktan %0,3'ten fazla farklıdır; bunlar 22 günde yoğunlaşır (ör. 05.01.2023) ve düzeltilmedi. Hedef açılış fiyatından hesaplandığı için bu farklar hedefi değiştirmez, göstergeleri etkiler. Duyarlılık hesabında ana sonuç değişmedi (6.1). Açılış fiyatları ikinci kaynakla karşılaştırılamadı.
- **Düzeltmelerin ulaşmadığı yerler:** Dondurulmuş canlı modeller (v1-v4) ve öğrenen kopyaların değişmeyen eğitim tabanı düzeltmelerden önceki veriyle hazırlandı; 08.02.2023 gününü içermeye devam eder. Öğrenen kopyaların geçmiş denemesi (Tablo 7) ve 5. bölümdeki önceki denemeler de eski veriye dayanır. 30.12.2026'ya kadarki canlı tahminler eksik veriyle üretildi ve değiştirilmedi.
- **Kısa canlı dönem:** Canlı test 27.11.2026'da başladı; v2 ve v3 14.12.2026'da, v4 21.12.2026'da eklendi. İlk haftalarda teknik nedenlerle kaçırılan günler oldu.
- **Örtüşen tahminler:** Ardışık günlerin beş günlük pencereleri örtüşür; aynı günün hisseleri birlikte hareket eder. Bağımsız gözlem sayısı tahmin sayısından çok daha azdır.
- **Çoklu deneme:** Aynı geçmiş dönemde çok sayıda model ve özellik kümesi denendi. En iyi görünen sonuç şansla ortaya çıkmış olabilir. Uç grup farkı ile v2, v3 ve v4'ün v1'le doğrudan karşılaştırması sonuçlar görüldükten sonra eklendi; bu ölçüler yalnız keşif amaçlıdır.
- **Farklı eğitim dönemleri:** v1-v2 2015'ten, v3-v4 2020'den itibaren eğitildi. v3 ve v4'ün 2021 testi yalnız yaklaşık dokuz aylık eğitim verisine dayanır; bu yılki günlük AUC değerleri 50'nin biraz altındadır.
- **Model boyutu dışındaki farklar:** v3 ve v4 "güçlü al" eşiğini daha sık aşar; sinyal sayıları modeller arasında doğrudan karşılaştırılamaz.
- **Sayısal hassasiyet:** Eğitim verisindeki çok küçük yuvarlama farkları tek bir tahmini 4-5 puan değiştirebilmektedir. Hisse-gün satırlarının küçük bir bölümünü etkileyen veri düzeltmesi de tahminlerin %5,0-%5,9'unun yönünü değiştirdi. Yalnız 08.02.2023 gününün çıkarılıp modellerin yeniden eğitilmesi bile tahminlerin %3,6-%4,2'sinin yönünü değiştirdi. Tek hisselik olasılıklar bu belirsizlikle okunmalıdır.
- **İşlem gerçekliği:** Açılış fiyatından işlem yapılabildiği varsayıldı; likidite ve fiyat limitleri modellenmedi.

## 9. Sonuç ve Sonraki Adımlar

Bu aşamada, incelenen modellerin beş günlük yönü basit kuraldan daha doğru tahmin ettiği gösterilemedi; aynı gün içindeki sıralamada zayıf bir bilgi gözlendi.

| Tarih | Planlanan iş |
|---|---|
| 30.12.2026'dan itibaren | Öğrenen kopyaların canlı denemesi; 30 biten günden önce yorumlanmayacak |
| 28.12.2026'dan itibaren | v1-v3'ün ilk beş ortak gününün düzgün çalışma yönünden incelenmesi |
| Şubat 2027 ortası | v1-v4 ortak gün karşılaştırması; v4 30 biten güne en erken 09.02.2027'de ulaşır |
| 17.02.2027'den sonra | Öğrenen kopyaların canlı sonuçlarının ilk değerlendirmesi (30 biten gün dolunca) |
| Her cuma | Özet, tartışma ve sınırlılıkların gözden geçirilmesi |
| Şubat-Mart 2027 | Yeni çeyrek bilançolarının v4'e kendiliğinden eklenmesinin denetlenmesi |

## 10. Beyanlar

- **Veri ve kod erişimi:** Kod, dondurulmuş modeller ve günlük tahmin kayıtları https://github.com/elifnurbektastr-crypto/bist_asistan adresinde açıktır. Ham fiyat verisi kaynak koşulları nedeniyle depoda yer almaz.
- **Yapay zekâ kullanımı:** Kodun, testlerin, istatistiksel analizlerin ve makale taslağının yazımında yapay zekâ aracı (Claude) kullanıldı. Araştırma kararları yazar tarafından verildi. Yazar; sonuç tablolarını, günlük raporları, makale metnini, kaynakların asıllarını ve kodu inceledi. Çalışmanın içeriğine ilişkin sorumluluk yazara aittir.
- **Çıkar çatışması:** Yazar, BIST 100 kapsamındaki bazı hisselerde kişisel yatırımı bulunduğunu beyan eder. Yazarın bu şirketlerle veya herhangi bir finans kuruluşuyla iş ilişkisi yoktur.
- **Finansman:** Bu çalışma için herhangi bir kurumdan maddi destek alınmamıştır.
- **Etik kurul:** Çalışmada insan katılımcı veya kişisel veri kullanılmadığı için etik kurul onayına başvurulmamıştır.
- **Yatırım tavsiyesi:** Bu çalışma yatırım tavsiyesi değildir.

## 11. Kaynakça ve Ekler

### Kaynakça

Bailey, D. H., Borwein, J. M., López de Prado, M. ve Zhu, Q. J. (2014). Pseudo-mathematics and financial charlatanism: The effects of backtest overfitting on out-of-sample performance. *Notices of the American Mathematical Society*, *61*(5), 458-471. https://doi.org/10.1090/noti1105

Büyükkör, Y. ve Doğan, S. (2024). Borsa endeks yönünün ağaç tabanlı topluluk makine öğrenmesi yöntemleri ile tahmini: BİST-100 örneği. *Bingöl Üniversitesi Sosyal Bilimler Enstitüsü Dergisi*, *27*, 324-335. https://doi.org/10.29029/busbed.1391790

Fama, E. F. (1970). Efficient capital markets: A review of theory and empirical work. *The Journal of Finance*, *25*(2), 383-417. https://www.jstor.org/stable/2325486

Fischer, T. ve Krauss, C. (2017). *Deep learning with long short-term memory networks for financial market predictions* (FAU Discussion Papers in Economics No. 11/2017). Friedrich-Alexander-Universität Erlangen-Nürnberg. https://hdl.handle.net/10419/157808

Gu, S., Kelly, B. ve Xiu, D. (2020). Empirical asset pricing via machine learning. *The Review of Financial Studies*, *33*(5), 2223-2273. https://doi.org/10.1093/rfs/hhaa009

Hailu, S. M. ve Vural, G. (2020). Testing the weak form market efficiency of Borsa Istanbul: An empirical evidence from Turkish banking sector stocks. *Journal of Economics, Finance and Accounting*, *7*(3), 236-249. https://doi.org/10.17261/Pressacademia.2020.1291

Harvey, C. R., Liu, Y. ve Zhu, H. (2014). *…and the cross-section of expected returns* (NBER Working Paper No. 20592). National Bureau of Economic Research. https://www.nber.org/papers/w20592

Ke, G., Meng, Q., Finley, T., Wang, T., Chen, W., Ma, W., Ye, Q. ve Liu, T.-Y. (2017). LightGBM: A highly efficient gradient boosting decision tree. *Advances in Neural Information Processing Systems*, *30*. https://proceedings.neurips.cc/paper_files/paper/2017/file/6449f44a102fde848669bdd9eb6b76fa-Paper.pdf

Kılıç, S. B., Paksoy, S. ve Genç, T. (2014). Forecasting the direction of BIST 100 returns with artificial neural network models. *International Journal of Latest Trends in Finance and Economic Sciences*, *4*(3), 759-765. https://um.edu.mt/library/oar/bitstream/123456789/70872/1/Forecasting_the_direction_of_BIST_100_returns_with_artificial_neural_network_models.pdf

Künsch, H. R. (1989). The jackknife and the bootstrap for general stationary observations. *The Annals of Statistics*, *17*(3), 1217-1241. https://doi.org/10.1214/aos/1176347265

Özdemir, M. (2022). Etkin piyasa hipotezinin yapısal kırılmalı ve doğrusal olmayan birim kök testleri ile analizi: Borsa İstanbul üzerine bir uygulama. *EKOIST Journal of Econometrics and Statistics*, *37*, 257-282. https://doi.org/10.26650/ekoist.2022.37.1135040

### Ek A. Özellik listesi

Bütün özellikler *t* günü kapanışında bilinen veriyle hesaplandı. ATR, 14 günlük ortalama gerçek aralıktır. Yönlü kalıplar +1 (yükseliş), −1 (düşüş) veya 0 değerini alır. Kesin kurallar `src/features/` altındaki koddadır.

| Grup | Özellik | Tanım |
|---|---|---|
| Fiyat ve hacim (v1) | getiri_1, getiri_5, getiri_20, getiri_60 | Son 1, 5, 20, 60 günlük getiri |
| | volatilite_20, volatilite_60, vol_orani | Günlük getirinin yıllıklandırılmış standart sapması ve ikisinin oranı |
| | ma20_uzaklik, ma50_uzaklik, ma20_ma50 | Kapanışın 20 ve 50 günlük ortalamaya, ortalamaların birbirine uzaklığı |
| | rsi_14 | 14 günlük göreli güç endeksi (Wilder) |
| | hacim_orani | TL hacminin 5 günlük ortalamasının 60 günlüğe oranı (log) |
| | gun_ici_aralik | (Yüksek − düşük) / kapanış |
| | goreli_getiri_20 | 20 günlük getirinin endekse göre farkı |
| Mum (v2) | govde, ust_golge, alt_golge, govde_1, govde_2 | Gövde ve gölgelerin günlük aralığa oranı; önceki iki günün gövdesi |
| | aralik_atr, bosluk_atr | Günlük aralığın ve açılış boşluğunun ATR'ye oranı |
| | seri | Art arda yükselen veya düşen gün sayısı (en çok 8) |
| | doji, cekic_asili, kayan_ters, yutan, harami, delen_bulut, yildiz, uc_asker_karga, marubozu | Mum kalıpları |
| | mum_net_5 | Yönlü mum sinyallerinin 5 günlük toplamı |
| Formasyon (v3) | direnc_uzaklik, destek_uzaklik | Son kesinleşmiş tepe ve dibe uzaklık / ATR |
| | tepe_egim, dip_egim | Son iki tepe ve dip arasındaki eğim / ATR |
| | zirve_60, dip_60 | 60 günlük en yüksek ve en düşüğe uzaklık |
| | ikili, obo, ucgen, bayrak | İkili dip/tepe, omuz-baş-omuz, üçgen kırılımı, bayrak (sinyal 5 gün sürer) |
| Haber (v3) | olumlu_5, olumsuz_5, haber_net_5, haber_sayisi_5 | Son 5 günün etiketli haber sayıları ve farkı |
| | olumlu_20, olumsuz_20, haber_net_20, haber_sayisi_20 | Aynı ölçüler, 20 gün |
| | haber_bugun, son_olumsuzdan_gun | O günün net haberi; son olumsuz haberden bu yana geçen gün (en çok 60) |
| Bilanço (v4) | kazanc_getirisi, defter_piyasa, satis_piyasa | Son 12 ay net kâr, özkaynak ve son 12 ay satışın piyasa değerine oranı |
| | roe, net_marj, borc_ozkaynak | Özkaynak kârlılığı, net kâr marjı, borç/özkaynak |
| | reel_kar_degisim, reel_satis_buyume | TÜFE ile düzeltilmiş yıllık değişim |
| | ceyrek_surpriz | Çeyrek kârının bir yıl önceki reel değerden farkı / özkaynak |
| | rapor_gun, log_piyasa_degeri | Son rapordan bu yana işlem günü (en çok 120); piyasa değerinin logaritması |

### Ek B. Model ayarları

| Ayar | Ortak model | Hisseye özel devam |
|---|---|---|
| n_estimators | 300 | 40 |
| learning_rate | 0,03 | 0,01 |
| num_leaves | 15 | 15 |
| min_child_samples | 500 | 100 |
| subsample / subsample_freq | 0,8 / 1 | 0,8 / 1 |
| colsample_bytree | 0,8 | 0,8 |
| reg_lambda | 1,0 | 1,0 |
| random_state | 42 | 42 |

### Ek C. Bütün deneyler

Farklar günlük AUC ×100 birimindedir; köşeli parantezler %95 güven aralığıdır. İlk dokuz deneyin ayrıntısı [deney günlüğündedir](deney-gunlugu.md).

| Tarih | Deney | Test dönemi | Sonuç | Karar |
|---|---|---|---|---|
| 25.11.2026 | 21 özellik, 5 model | 2019-2026 | LightGBM doğruluk %47,8, AUC 0,476 | Ret |
| 25.11.2026 | Yalnız hisseye özgü özellikler | 2019-2026 | Doğruluk %52,1, AUC 0,516 | Kabul |
| 25.11.2026 | Hisse grupları ve hisseye ince ayar | 2019-2026 | İnce ayar %52,3; fark 0,3 puanın altında | İnce ayar seçildi |
| 25.11.2026 | 0,60 olasılık eşiği | 2019-2026 | İsabet %57,9, kapsam %14 | Sinyal tanımı oldu |
| 25.11.2026 | 20 günlük oynaklık tahmini | 2019-2026 | Hata 0,110; basit yöntem 0,140 | Kabul (yan ürün) |
| 25.11.2026 | On hisselik model portföyü | 2019-2026 | Yıllık %34,9; eşit ağırlık %56,2; rastgele on hisse %37,7 | Ret |
| 14.12.2026 | Mum + formasyon | 2019-2026 | +0,14 [−0,18; +0,47] | Ölçüt sağlanmadı |
| 14.12.2026 | Yalnız formasyon | 2019-2026 | −0,10 [−0,41; +0,21] | Katkı gösterilemedi |
| 14.12.2026 | Yalnız mum (keşif) | 2019-2026 | +0,25 [+0,06; +0,44] | v2 olarak izleniyor |
| 14.12.2026 | KAP haber etiketleri | 2021-2026 | +0,08 [−0,26; +0,43] | Ölçüt sağlanmadı; v3'te izleniyor |
| 15.12.2026 | Hedef: piyasayı geçme | 2019-2026 | Günlük AUC 51,73; mevcut hedef 51,96 | Ret |
| 15-16.12.2026 | Bilanço (v4 − v3), ilk deneme | 2021-2026 | −0,22 [−1,01; +0,54] | Katkı gösterilemedi |
| 15-16.12.2026 | Bilanço (v4 − v3), tam yayın tarihleri | 2021-2026 | −0,05 [−0,75; +0,66] | v4'te izleniyor |
| 16.12.2026 | Bilanço, v2 düzeninde | 2019-2026 | +0,24 [−0,38; +0,87] | Katkı gösterilemedi |
| 16.12.2026 | Değerleme özellikleri, 428 hisseyle eğitim, 81 hissede test | 2019-2026 | +0,33 [−0,09; +0,76] | Katkı gösterilemedi |
| 16.12.2026 | Bütün BIST ile eğitim, 81 hissede test | 2019-2026 | +0,38 [−0,02; +0,77] | Katkı gösterilemedi |
| 25-28.12.2026 | Öğrenen kopyalar, ortak hata defteri | 2021-2026 | Aylık +0,10 [−0,26; +0,47]; iki haftalık +0,12 [−0,26; +0,51]; haftalık +0,02 [−0,36; +0,39] | Tasarım bırakıldı |
| 29-30.12.2026 | Öğrenen kopyalar, alan bazlı ders | 2021-2026 | Günlük +0,18 [−0,22; +0,57]; haftalık +0,20 [−0,17; +0,57]; iki haftalık +0,24 [−0,13; +0,61]; aylık +0,18 [−0,16; +0,54] | Ölçüt sağlanmadı; canlı denemede izleniyor |
| 30.12.2026 | Düzeltilmiş veriyle geçmiş test (v1-v4) | 2021-2026 | v1 +0,00 [−0,12; +0,13]; v2 −0,01 [−0,17; +0,14]; v3 −0,04 [−0,22; +0,14]; v4 −0,03 [−0,26; +0,19] | Ölçüm amaçlı; aynı gün aşağıdaki hesapla değiştirildi |
| 30.12.2026 | 08.02.2023 çıkarılmış veriyle geçmiş test (v1-v4) | 2021-2026 | v1 +0,02 [−0,13; +0,17]; v2 −0,01 [−0,16; +0,14]; v3 −0,02 [−0,18; +0,13]; v4 −0,17 [−0,33; +0,00] | Ölçüm amaçlı; ana sonuç oldu |
| 30.12.2026 | Duyarlılık: ayrıca 931 kapanış ikinci kaynaktan (v1-v4) | 2021-2026 | v1 +0,05 [−0,14; +0,24]; v2 +0,05 [−0,13; +0,22]; v3 +0,10 [−0,11; +0,31]; v4 −0,20 [−0,39; +0,01] | Ana sonucu değiştirmedi; yalnız duyarlılık |
| 01.01.2027 | v2, v3 ve v4'ün v1 ile karşılaştırılması (keşif) | 2021-2026 | v2 +0,28 [+0,03; +0,52]; v3 +0,09 [−0,74; +0,95]; v4 +0,02 [−0,88; +0,94] | Önceden planlanmadı; doğrulanmadı |
