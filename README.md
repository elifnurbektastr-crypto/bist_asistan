# 📈 BIST Yatırım Araştırma Asistanı

[![Testler](https://github.com/elifnurbektastr-crypto/bist_asistan/actions/workflows/testler.yml/badge.svg)](https://github.com/elifnurbektastr-crypto/bist_asistan/actions/workflows/testler.yml)
[![Günlük ileri test](https://github.com/elifnurbektastr-crypto/bist_asistan/actions/workflows/gunluk.yml/badge.svg)](https://github.com/elifnurbektastr-crypto/bist_asistan/actions/workflows/gunluk.yml)
[![Lisans: MIT](https://img.shields.io/badge/lisans-MIT-blue.svg)](LICENSE)

> **English summary.** A research assistant for Borsa Istanbul (BIST 100) stocks: data pipeline, 5-day direction models, a hand-written backtest engine, dividend analysis and a free charting tool in one Streamlit app. The focus is honest evaluation. Models are tested walk-forward (2019–2026) against simple baselines, and three frozen models make live predictions every trading day on GitHub Actions. Each prediction is recorded before the next session opens and locked in a SHA-256 hash chain; missed days are never backfilled. Result so far: the direction model does **not** beat the "always up" baseline (52.3% vs 54.4%) or an equal-weight portfolio, while the volatility model beats its baseline every year. Educational project, not investment advice.

BIST hisseleri için **veri analizi**, **makine öğrenmesi tahmini**, **strateji backtest'i**, **temettü analizi** ve **ücretsiz bir grafik/çizim aracını** tek bir uygulamada birleştiren bir araştırma asistanı.

Kullanıcı bir hisse seçer ve şu sorulara cevap bulur:

> 🔎 *"ASELS son 1 yılda TL'de ve dolarda ne kadar kazandırdı, ne kadar oynaktı?"*
> 🧪 *"THYAO'da 20/50 hareketli ortalama stratejisi al-ve-tut'u geçer miydi (komisyon dahil)?"*
> 💰 *"Son 12 ayda %5'ten fazla temettü veren ve 5 yıldır kesintisiz ödeyen hisseler hangileri?"*
> 🤖 *"Makine öğrenmesi modeli gerçekten işe yarıyor mu?"* (Cevap: dürüstçe hayır; ayrıntılar aşağıda.)

> ⚠️ **Yasal uyarı:** Bu proje eğitim ve portföy amaçlıdır. Yatırım tavsiyesi değildir. Gerçek para ile işlem yapmaz.

![Grafik sekmesi: mum grafiği, göstergeler ve çizim araçları](docs/ekran/grafik.png)

---

## 📊 Sonuçlar

Aşağıdaki geçmiş test sonuçlarının hepsi modelin eğitimde görmediği yıllardandır (walk-forward, 2019-2026, 81 hisse).

**Yön tahmini (5 işlem günü):** Model, basit çıtayı geçemedi.

| | Doğruluk | AUC (0,5 = yazı tura) |
|---|---|---|
| "Hep yükselir" (çıta) | **%54,4** | – |
| LightGBM + hisseye ince ayar (v1) | %52,3 | 0,516 |
| Rastgele | %50,0 | 0,500 |

**Volatilite tahmini (20 gün):** Hata, basit yönteme göre %21 daha düşük; her yıl çıtanın önünde.

**Portföy backtest'i** (2019-01 → 2026-11, işlem başı %0,15 maliyet):

| Portföy | Yıllık getiri (TL) |
|---|---|
| Eşit ağırlıklı 81 hisse | **%56,2** |
| XU100 al-ve-tut (temettü hariç) | %39,0 |
| Rastgele 10 hisse (20 tekrar ortalaması) | %37,7 |
| Model portföyü (eşik 0,60) | %34,9 |

Eşit ağırlıklı portföyün üstünlüğünün bir kısmı, listenin bugünkü BIST 100'den seçilmesinden gelir (survivorship bias). Hisse getirileri temettü içerir, XU100 içermez; temettülü endeksle fark model aleyhine daha da açılır.

**Mum, formasyon ve haber eklemek işe yarıyor mu?** (geçmiş test, 2021-2026)

| | v1 | v2: + mumlar | v3: + mum, formasyon, haber |
|---|---|---|---|
| Günlük AUC ×100 (50 = yazı tura) | 51,96 | 52,25 | 52,18 |
| Doğruluk | %52,7 | %52,7 | %51,9 |

Farklar çok küçük. Üç model bu yüzden canlı olarak da yan yana sınanıyor: v1 27.11.2026'dan, v2 ve v3 14.12.2026'dan beri. Güncel canlı sonuçlar `ileri_test/ileri_test.xlsx` dosyasındadır; kesinleşen gün sayısı henüz yorum yapmak için çok az. Bütün deneyler, başarısız olanlar dahil: [docs/deney-gunlugu.md](docs/deney-gunlugu.md).

---

## 🖼️ Ekran görüntüleri

| Hisse analizi | KAP haberleri |
|---|---|
| ![Hisse analizi](docs/ekran/analiz.png) | ![KAP haberleri](docs/ekran/haberler.png) |
| **Backtest** | **Model performansı** |
| ![Backtest](docs/ekran/backtest.png) | ![Model performansı](docs/ekran/model.png) |
| **Temettü** | |
| ![Temettü](docs/ekran/temettu.png) | |

---

## 🎯 Projenin amacı

Fintech stajı başvuruları için şu becerileri tek bir projede göstermek:

| Beceri | Projede nerede? |
|---|---|
| Veri mühendisliği, API kullanımı | Veri katmanı (yfinance, TCMB EVDS) |
| Makine öğrenmesi ve dürüst model değerlendirme | Tahmin modülü |
| Finansal analiz, risk metrikleri | Backtest motoru |
| Ürün geliştirme, kullanıcı ihtiyacı analizi | Ücretsiz grafik/çizim aracı, Streamlit arayüzü |

---

## 🏗️ Mimari

```
┌──────────────────────────────────────────────────────────┐      ┌───────────────────────────┐
│ Kullanıcı arayüzü (Streamlit)                           │      │ Admin sayfası (sadece      │
│ [Grafik] [Analiz] [KAP] [Temettü] [Backtest] [Model]    │      │ yerel, 127.0.0.1)          │
└───────────────┬──────────────────────────┬──────────────┘      └─────────────┬─────────────┘
                │ okur                     │ duyuru / geri bildirim            │ günceller
                ▼                          ▼                                   ▼
 ┌────────────┐ ┌────────────┐ ┌────────────┐ ┌──────────────┐ ┌──────────────────────────┐
 │ Veri       │ │ ML Tahmin  │ │ Backtest   │ │ Depo (SQLite │ │ İleri test (her akşam,   │
 │ Katmanı    │ │ Modülü     │ │ Motoru     │ │ → Supabase)  │ │ parmak izi zinciri, git) │
 └─────┬──────┘ └────────────┘ └────────────┘ └──────────────┘ └──────────────────────────┘
       ▼
 yfinance (BIST, .IS) · TCMB EVDS (kur, enflasyon) · KAP bildirimleri · parquet önbellek
```

---

## 📁 Klasör yapısı

```
bist_asistan/
├── README.md
├── requirements.txt
├── .env.example            # API anahtarı şablonu (gerçek .env commit edilmez)
├── .gitignore
├── src/
│   ├── config.py           # hisse listesi, tarih aralıkları, komisyon oranı
│   ├── depo.py             # duyurular ve geri bildirimler (SQLite → yayında Supabase)
│   ├── yonetim.py          # admin işleri: elle veri doğrulama/kaydetme, git kaydı, komutlar
│   ├── data/
│   │   ├── fetch.py        # yfinance + EVDS veri çekme, ham/düzeltilmiş fiyat
│   │   ├── cache.py        # parquet ile yerel önbellek
│   │   ├── quality.py      # veri kalitesi kontrolleri (eksik gün, limit aşımı, bölünme)
│   │   ├── kap*.py         # KAP bildirimleri: toplama, metin, kural tabanlı etiket
│   │   ├── dividends.py    # temettü geçmişi, özet, yaklaşanlar, filtreleme
│   │   └── guncelle.py     # tüm veriyi güncelleyen komut: python -m src.data.guncelle
│   ├── features/
│   │   ├── mum.py, formasyon.py, haber.py   # v2 ve v3 özellikleri
│   │   └── indicators.py   # getiri, volatilite, RSI, MA, makro özellikler
│   ├── models/
│   │   ├── train.py        # walk-forward eğitim
│   │   ├── evaluate.py     # metrikler + baseline karşılaştırması
│   │   └── predict.py
│   ├── charting/
│   │   └── chart.py        # mum verisi (bölünme düzeltmeli), haftalık/aylık, indikatörler, Plotly tanımı
│   ├── backtest/
│   │   ├── engine.py       # vektörel backtest motoru (kendi yazdığımız)
│   │   ├── strategies.py   # al-ve-tut, MA kesişimi, RSI, ML sinyali
│   │   └── metrics.py      # toplam getiri, CAGR, Sharpe, max drawdown, win rate
│   └── ileri_test/         # günlük tahmin, açılış kaydı, parmak izi zinciri, Excel, model karşılaştırması
├── app/
│   ├── streamlit_app.py    # kullanıcı arayüzü
│   ├── ortak.py            # veri yükleme, grafik teması, duyuru, geri bildirim
│   ├── sekmeler/           # grafik, analiz, haberler, temettu, backtest, model, sinyaller (varsayılan kapalı)
│   ├── bilesenler/grafik/  # özel grafik bileşeni (index.html + grafik.js): çizim araçları, localStorage
│   └── admin_app.py        # yönetici sayfası (sadece yerel bilgisayarda)
├── referans/
│   └── bist100.csv         # hisse evreni (kaynak ve tarih referans/README.md'de)
├── ileri_test/             # ileri test kayıtları (git'te, her gün otomatik commit)
│   ├── tahminler/          # günlük tahmin dosyaları (YYYY-AA-GG.csv), değiştirilemez
│   ├── acilislar/          # sabah kaydedilen açılış fiyatları (YYYY-AA-GG.csv)
│   ├── zincir.csv          # tahminlerin SHA-256 parmak izi zinciri
│   ├── acilis_zincir.csv   # açılış kayıtlarının parmak izi zinciri
│   ├── model_surumu.json   # dondurulmuş modelin parmak izi
│   ├── v2/                 # mumlu v2 modeli: kendi modeli, tahminleri ve parmak izi zinciri
│   ├── v3/                 # mum + formasyon + haber modeli; haber_gecmisi.csv: canlı toplama öncesi kural etiketleri
│   └── ileri_test.xlsx     # korumalı Excel raporu (kayıtlardan üretilir)
├── notebooks/
│   └── 01_kesif.ipynb      # keşifsel veri analizi
├── data/                   # parquet önbelleği ve çizim JSON'ları (git'e girmez)
├── tests/
└── docs/
    ├── mulakat-notlari.md  # her modül için "mülakatta nasıl anlatırım"
    └── deney-gunlugu.md    # ML iyileştirme deneyleri ve sonuçları
```

---

## 🧩 Modüller

### 1. Veri katmanı
- **Hisseler:** Önce BIST 100 (`referans/bist100.csv`), ileride tüm BIST. XU100.IS endeksi karşılaştırma ölçütüdür. Fiyatlar 2015'ten itibaren.
- **Makro veri:** USD/TRY (yfinance `TRY=X`), TÜFE (`TP.TUKFIY2025.GENEL`, 2025=100) ve politika faizi (`TP.APIFON4`) TCMB EVDS'ten. Anahtar yoksa bu kısım atlanır.
- Veriler `data/` klasöründe parquet olarak önbelleğe alınır; sonraki çalıştırmalarda sadece eksik günler indirilir.
- **Ham + düzeltilmiş fiyat:** Grafikte o gün gerçekte işlem gören fiyat, getiri ve backtest hesaplarında bölünme + temettü düzeltilmiş fiyat kullanılır.
- **Kalite kontrolleri:** eksik gün, tatil satırları (Yahoo tatilleri önceki fiyatla dolduruyor, temizlenir), ±%10 limit aşımı, bölünme hesabının doğrulanması.
- **Bilinen sınırlamalar:**
  - Yahoo BIST verisini zaman zaman engelliyor; kod yeniden dener, olmazsa önbelleğe döner.
  - Bedelli sermaye artırımları Yahoo'da düzeltilmiyor, bu günlerde sahte düşüşler görülebilir.
  - Hisse listesi bugünkü BIST 100'dür (survivorship bias).
  - TÜFE ay bittikten sonra açıklanır; özelliklerde `tufe_yayin_tarihi` kullanılmalıdır (look-ahead).

### 1b. Temettü
- **Geçmiş:** Her ödeme hem o gün ödenen TL hem de bugünkü hisse sayısı bazında. Bedelsiz bölünmelerden sonra verimin doğru hesaplanması için bu ayrım gerekli.
- **Özet tablo:** son temettü tarihi ve tutarı, son 12 ay toplam TL ve verim, kesintisiz temettü yılı.
- **Yaklaşan temettüler:** yfinance'ten gelir, **doğrulanmamıştır** (resmi kaynak KAP); ekranda bu etiketle gösterilir.
- **Filtreleme:** minimum verim, minimum TL, önümüzdeki N gün içinde hak kullanımı, kesintisiz yıl, sektör.
- Tutarlar brüttür (stopaj düşülmemiştir).

### 2. ML tahmin modülü
- **Hedef:** Önümüzdeki 5 işlem gününde getirinin pozitif olup olmayacağı (sınıflandırma). Alternatif: 20 günlük volatilite tahmini (regresyon). Volatilite tahmini genelde daha başarılı olur, ikisi de denenebilir.
- **Özellikler:** Gecikmeli getiriler, hareketli ortalamalar, RSI, volatilite, hacim değişimi, XU100 getirisi, USD/TRY değişimi
- **Modeller:** Önce Logistic Regression (baseline), sonra Random Forest / LightGBM. Hiyerarşik yaklaşım: tüm hisselerden ortak model → benzer hisse grupları → hisseye göre ince ayar.
- **Özellik seçimi:** Piyasa geneli özellikler (endeks, kur, enflasyon, faiz) modeli piyasa zamanlamasına itip 2022 rejim değişiminde ters tahmine yol açtığı için varsayılan setten çıkarıldı (bkz. deney günlüğü, Deney 1-2).
- **Aşama 2 sonucu (2019-2026, walk-forward):** Yön modeli doğrulukta "hep yükselir" çıtasını (%54,4) geçemedi (%52,3, AUC 0,516). Model en emin olduğu %14'lük dilimde %57,9 isabet sağladı. Volatilite modeli her yıl basit çıtayı geçti (hata %21 daha düşük).
- **Değerlendirme kuralları (çok önemli):**
  - Zaman serisi olduğu için **rastgele bölme yok**. `TimeSeriesSplit` / walk-forward doğrulama kullanılır.
  - **Look-ahead bias** olmamalı. Hiçbir özellik geleceğe ait bilgi kullanamaz.
  - Model her zaman basit baseline'larla karşılaştırılır ("hep yükselir" tahmini, rastgele tahmin).
  - Sonuçlar dürüstçe raporlanır. %52–55 doğruluk finansta normaldir, abartılmaz.
- **İyileştirme deneyleri:** Model tek seferde bırakılmaz, adım adım geliştirilir. Her deney `docs/deney-gunlugu.md` dosyasına kaydedilir (ne değişti, sonuç ne oldu):
  - Yeni özellikler eklemek (makro veriler, sektör endeksi, hacim anomalileri)
  - Farklı hedefler denemek (5 gün yerine 20 gün, yön yerine volatilite)
  - Hiperparametre ayarı (sadece walk-forward doğrulama üzerinde)
  - Sadece model "emin" olduğunda sinyal üretmek (olasılık eşiği)
- **Aşırı öğrenme alarmı:** Doğruluk birden %65'in üstüne çıkarsa bu bir başarı değil, büyük ihtimalle veri sızıntısı veya aşırı öğrenme (overfitting) işaretidir. Böyle bir durumda sonuç kabul edilmeden önce kontrol edilir.
- **Asıl başarı ölçütü** doğruluk oranı değil, modelin sinyaliyle yapılan stratejinin komisyon dahil al-ve-tut'u geçip geçmediğidir.

### 2b. İleri test (paper trading)
Backtest geçmişe bakar; ileri test ise modeli **gerçek zamanlı** sınar: tahmin yapıldığı anda gelecek gerçekten bilinmez.
- Her iş günü akşamı (GitHub Actions, 19:35 + yeniden denemeler; bilgisayar kapalıyken de çalışır) BIST 100 için tahmin üretilir.
- Her iş günü sabahı (seans açıldıktan sonra, yeniden denemelerle) 100 hissenin açılış fiyatı ayrı bir parmak izi zinciriyle kaydedilir; bu kayıt sadece o gün seans bitmeden yapılabilir.
- **Ara durum:** Her tahmin için girişten sonraki her günün kapanışına göre o ana kadarki getiri izlenir (1. gün … 5. gün); kesin sonuç 5. gün.
- **Dondurulmuş model:** İleri test boyunca model değişmez; parmak izi git'te, dosya değişirse tahmin üretilmez.
- **Değiştirilemezlik:** Günlük tahmin dosyaları SHA-256 parmak iziyle birbirine zincirlenir ve git'e commit'lenir. Tek bir sayı değişse `python -m src.ileri_test.gunluk --dogrula` hangi günde olduğunu söyler.
- **Süre kuralı:** Bir günün tahmini en geç ertesi seans açılışına (09:55) kadar yapılabilir; kaçırılan günler sonradan doldurulmaz.
- **Sonuçlar:** 5 iş günü dolunca gerçekleşen getiri hesaplanır ve walk-forward beklentisiyle karşılaştırılır.
- **Excel (`ileri_test/ileri_test.xlsx`, korumalı):** Özet · Tahminler · Gözlemler (sabah açılış / akşam kapanış) · Hisse Özeti · Hisse Kartı (genel bilgi) · Haftalık İsabet · Model karşılaştırma · Günlük · Bütünlük.
- **v2 (2026-12-14'ten itibaren):** v1'in yanında, 18 mum özelliği eklenmiş ikinci model çalışır. Mimari, ayarlar ve eğitim dönemi v1 ile aynıdır; iki modelin farkı mumların katkısını ölçer.
- **KAP haberleri:** Aynı görev BIST 100 bildirimlerini toplar; kâr payı, finansal rapor, ihale, sermaye artırımı ve kredi notu bildirimlerini kuralla etiketler. v1 ve v2 haberleri kullanmaz.
- **v3 (2026-12-14'ten itibaren):** v2 + grafik formasyonları + kuralla etiketlenen KAP haberleri (19:35'e kadar yayımlananlar). Haber arşivi 2020'de başladığı için eğitimi 2020-04'ten başlar. Haberler eksiksiz toplanmadan tahmin yapmaz.

### 3. Backtest motoru
- `pandas` ile **kendimiz yazıyoruz** (hazır kütüphane yerine). Böylece mülakatta her satırı açıklayabiliriz.
- **Stratejiler:** Al-ve-tut (karşılaştırma ölçütü), MA kesişimi, RSI, ML model sinyali
- **Gerçekçilik:** İşlem komisyonu (varsayılan %0,1, `config.py`'den ayarlanır), sinyal ertesi günün açılışında uygulanır.
- **Metrikler:** Toplam getiri, yıllık getiri (CAGR), Sharpe oranı, maksimum düşüş (max drawdown), işlem sayısı, kazanma oranı
- **TL ve USD bazlı getiri** ayrı gösterilir. Türkiye'de yüksek enflasyon nedeniyle bu önemli bir fark yaratır ve projeyi diğerlerinden ayırır.
- **Türkiye'ye özgü gerçekçilik:** Piyasa dışındaki nakit politika faizi kazanır (para piyasası fonu varsayımı); Sharpe'ta risksiz faiz = politika faizi. İşlem maliyeti %0,1 komisyon + %0,05 kayma.
- **ML portföyü:** 5 günde bir, eşiği aşan en güçlü 10 hisse. Karşılaştırma: XU100, eşit ağırlıklı 81 hisse, rastgele 10 hisse.
- **Aşama 3 sonucu (2019-2026):** ML portföyü yıllık %35 (TL) ile eşit ağırlıklı portföyün (%56) ve rastgele seçimin (%38) gerisinde kaldı; maliyetsiz senaryoda da geride. Model sinyali al-ve-tut'u geçmiyor. Ayrıntılar: `docs/deney-gunlugu.md`.

### 4. ~~LLM ajanı~~ (kapsam dışı bırakıldı)
İlk planda Claude API ile araç çağıran bir sohbet ajanı vardı. Claude API'nin ücretsiz bir modeli olmadığı ve yayındaki uygulamada herkesin geliştiricinin API anahtarıyla sohbet etmesi kontrolsüz maliyet yaratacağı için bu modül **bilinçli olarak çıkarıldı**. Araçlara dönüşebilecek fonksiyonlar (`chart.son_degerler`, `predict.gecmis_basari`, backtest ve temettü fonksiyonları) zaten modüler olduğu için ileride eklenebilir.

### 5. Ücretsiz grafik ve çizim aracı
Piyasadaki popüler grafik platformları, birkaç çizim ve indikatörden sonra ücretli üyelik istiyor. Bu modül, temel teknik analiz ihtiyacını **tamamen ücretsiz ve sınırsız** karşılayan basit bir alternatif.

- **Mum grafiği** (Plotly), hacim çubukları, zaman aralığı seçimi (günlük / haftalık / aylık)
- **Çizim araçları:** trend çizgisi, yatay destek/direnç çizgisi, dikdörtgen bölge, serbest çizim, silgi (Plotly'nin yerleşik çizim modları). **Çizim sayısında sınır yok.**
- **İndikatörler:** MA, EMA, RSI, MACD, Bollinger Bantları. Aynı anda istenildiği kadar eklenebilir.
- **Çizimleri kaydetme:** Kullanıcının çizimleri hisse bazında **kendi tarayıcısında** (localStorage) saklanır ve hisse tekrar açıldığında geri yüklenir. Sunucuda saklansaydı yayında tüm kullanıcılar aynı çizimleri görür ve sunucu yeniden başladığında silinirdi. Başka cihaza taşımak için "JSON indir / yükle"; yüklenen dosya temizlenir (sadece izinli şekil alanları).
- **Fiyat:** Bölünmeye göre düzeltilmiş (temettüye göre değil): son fiyat aracı kurumdakiyle aynı, bedelsizler sahte uçurum oluşturmaz.
- **Teknik:** Streamlit'in hazır grafiği çizimleri Python'a döndürmediği için derleme gerektirmeyen küçük bir özel bileşen yazıldı (Plotly.js yerel dosyadan, CDN yok).
- **Sınırlamalar (açıkça belirtilmeli):** Veri gecikmeli gelir (anlık değil), çizimler kullanıcı hesabına değil tarayıcıya kaydedilir (başka cihazda görünmez), otomatik formasyon tanıma yoktur.
- Başka bir platformun adı, logosu veya tasarımı kopyalanmaz. Kendi özgün arayüzümüz olur.

### 6. Streamlit arayüzü
- **Sekmeler:** Grafik (çizim araçlı) · Hisse Analizi · KAP Haberleri · Temettü · Backtest (strateji seçimi ve sermaye eğrisi) · Model Performansı
- Kullanıcılar kısa geri bildirim bırakabilir (👍/👎 ve en fazla 200 karakter not), yöneticinin duyuruları sayfanın üstünde görünür.
- **Güncel model sinyalleri uygulamanın herkese açık sayfasında gösterilmez** (yatırım tavsiyesi algısı / SPK düzenlemesi); sadece modelin geçmiş ve ileri test performansı gösterilir. İleri test kayıtları ise sonradan değiştirilmediği denetlenebilsin diye bu depoda açıktır; alım satım önerisi değildir.
- Geçmiş veriler önbellekten okunur; önbelleği günlük görev günceller. Seans içinde 15 dakika gecikmeli fiyat ayrıca alınır.
- Herkese açık demo henüz yayında değil.

### 7. Yönetici (admin) sayfası
- **Sadece yerel bilgisayarda çalışır, internete açılmaz**; bu yüzden şifre gerekmez. İki katmanlı koruma: sadece `127.0.0.1:8502` adresini dinler ve başlatma betiğinin koyduğu ortam değişkeni yoksa hiçbir şey göstermez.
- Başlatma: `powershell -ExecutionPolicy Bypass -File admin_baslat.ps1`
- **Sayfalar:** Durum (veri tarihi, ileri test kayıtları, zincir bütünlüğü, veri kalitesi, görev günlüğü) · Duyurular (yayınla/kapat, bitiş tarihi) · Geri bildirimler · Güncel tahminler (sadece burada) · Elle veri girişi (sermaye artırımı düzeltmeleri, hisse listesi; doğrulama + otomatik git kaydı) · Veri işlemleri (güncelleme, doğrulama, Excel, backtest raporu, yaklaşan temettüler).
- Duyurular ve geri bildirimler kullanıcı sayfasıyla aynı depoyu (`src/depo.py`) kullanır.

---

## 🗺️ Geliştirme planı

Her aşama bitince çalışır durumda olmalı ve ayrı commit'lenmeli.

- [x] **Aşama 0: Kurulum.** Klasör yapısı, `requirements.txt`, `.gitignore`, `.env.example`, git init
- [x] **Aşama 1: Veri katmanı.** Veri çekme, önbellek ve testler. Keşif notebook'u.
- [x] **Aşama 2: Özellikler ve ML.** Walk-forward eğitim, baseline karşılaştırması, sonuç raporu
- [x] **Aşama 3a: İleri test.** Dondurulmuş model, günlük tahmin, parmak izi zinciri, korumalı Excel, otomatik günlük görev
- [x] **Aşama 3: Backtest.** Motor, 4 strateji, metrikler, TL/USD karşılaştırması, testler
- [x] **Aşama 4: Streamlit.** Analiz, Temettü, Backtest ve Model sekmeleri, geri bildirim
- [x] **Aşama 4a: Admin sayfası.** Elle veri girişi, duyurular, geri bildirimler, veri güncelleme (yerel)
- [x] **Aşama 4b: Grafik aracı.** Mum grafiği, indikatörler, çizim araçları, çizimleri kaydetme
- ~~**Aşama 5: LLM ajanı.**~~ Kapsam dışı bırakıldı (ücretsiz model yok, yayında maliyet riski)
- [ ] **Aşama 6: Cila.** README'ye ekran görüntüleri ve sonuç tabloları (tamam), otomatik testler (tamam), herkese açık demo

---

## 🤖 Claude Code için çalışma talimatları

Bu projeyi geliştiren kişi bir **YBS öğrencisi** ve projeyi staj mülakatlarında anlatacak. Bu yüzden:

1. **Aşama aşama ilerle.** Bir aşamayı bitirip çalıştığını göstermeden diğerine geçme. Her aşamanın sonunda ne yaptığını kısaca özetle.
2. **Önemli kararları bana sor.** Model seçimi, hedef değişken veya strateji gibi konularda seçenekleri artı ve eksileriyle sun, kararı ben vereyim.
3. **Her aşamanın sonunda** `docs/mulakat-notlari.md` dosyasına o modül için şunları ekle: ne yaptık, neden böyle yaptık, karşılaşılan sorunlar, olası mülakat soruları ve cevapları.
4. **Kod okunabilir olsun.** Fonksiyonlarda kısa Türkçe docstring olsun, gereksiz karmaşıklık olmasın.
5. **Finansal doğruluk:** Look-ahead bias, survivorship bias ve gerçekçi olmayan varsayımlara karşı dikkatli ol. Gördüğün riskleri açıkça belirt.
6. **Güvenlik:** API anahtarları asla koda veya git'e girmesin, sadece `.env` dosyasında olsun.
7. **Testler:** Backtest metrikleri ve özellik hesaplamaları için `pytest` testleri yaz.

---

## 🚀 Kurulum

```bash
git clone https://github.com/elifnurbektastr-crypto/bist_asistan.git
cd bist_asistan
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
copy .env.example .env        # sonra .env içine kendi anahtarlarını yaz
streamlit run app/streamlit_app.py
```

Testler: `pip install pytest` ve `pytest`. Her gönderimde GitHub Actions'ta da çalışırlar; fiyat verisi isteyen uygulama testleri orada atlanır.

Windows'ta yerel başlatma betikleri: `uygulama_baslat.ps1` (kullanıcı sayfası, 8501) ve `admin_baslat.ps1` (admin, 8502).

**.env değişkenleri:**
```
EVDS_API_KEY=        # TCMB makro verisi için (opsiyonel)
```

---

## 🛠️ Teknolojiler

Python · pandas · numpy · pyarrow · JavaScript (Plotly.js, Streamlit özel bileşeni) · scikit-learn · LightGBM · yfinance · evds · Plotly · Streamlit · Supabase · GitHub Actions · pytest

---

## 📄 Lisans

Kod [MIT lisansı](LICENSE) ile paylaşılır. Fiyat, KAP ve TCMB verileri kendi kaynaklarının kullanım koşullarına tabidir ve bu lisansın kapsamında değildir.

**Teşekkür:** Geçmiş KAP bildirimleri, Ozan Mart'ın açık kaynak [kap](https://github.com/ozanmart/kap) paketiyle (MIT) toplandı; bildirim metnini sayfadan ayıklayan fonksiyon da bu paketten uyarlandı. Telif ve lisans metni: [THIRD_PARTY_LICENSES](THIRD_PARTY_LICENSES).

---

*Bu proje AI destekli geliştirme araçları (Claude Code) kullanılarak geliştirilmiştir. Tüm tasarım kararları geliştirici tarafından verilmiş ve doğrulanmıştır.*
