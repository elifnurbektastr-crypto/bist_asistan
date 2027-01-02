# BIST Yatırım Araştırma Asistanı

[![Testler](https://github.com/elifnurbektastr-crypto/bist_asistan/actions/workflows/testler.yml/badge.svg)](https://github.com/elifnurbektastr-crypto/bist_asistan/actions/workflows/testler.yml)
[![Günlük ileri test](https://github.com/elifnurbektastr-crypto/bist_asistan/actions/workflows/gunluk.yml/badge.svg)](https://github.com/elifnurbektastr-crypto/bist_asistan/actions/workflows/gunluk.yml)
[![Lisans: MIT](https://img.shields.io/badge/lisans-MIT-blue.svg)](LICENSE)

Borsa İstanbul hisselerinin beş işlem günlük yönü makine öğrenmesiyle tahmin edilebilir mi? Bu proje soruyu iki yolla sınar: modelin görmediği yıllarda geçmiş test ve tahminlerin seans açılmadan kaydedildiği canlı test. Yanında fiyat grafiği, KAP haberleri, temettü ve backtest ekranları olan bir Streamlit uygulaması vardır.

**Şu ana kadarki cevap:** Modeller "her hisse yükselir" diyen basit kuralı geçmiş testte geçemedi. Aynı gün içinde hisseleri sıralamada zayıf bir bilgi görüldü. Canlı test sonuç çıkarmak için henüz kısa.

> Eğitim ve araştırma amaçlıdır, yatırım tavsiyesi değildir. Gerçek parayla işlem yapmaz.

> **English summary.** Can machine learning predict the five-day direction of Borsa Istanbul stocks? Four frozen LightGBM models (v1–v4) are evaluated walk-forward and in a live test, where each prediction is committed before the next session opens. In the historical test none of them beat the "always up" rule (51.7–52.8% vs 53.0%). Not investment advice.

![Grafik sekmesi](docs/ekran/grafik.png)

## Sonuçlar

Geçmiş test: 2021-2026, 81 hisse, model başına 119.425 tahmin. Her yıl, modelin eğitimde görmediği veriyle sınandı.

| Model | Kullandığı bilgi | Doğruluk | Günlük AUC ×100 (50 = yazı tura) |
|---|---|---|---|
| "Hep yükselir" kuralı | yok | **%53,0** | – |
| v1 | fiyat ve hacim | %52,65 | 52,03 |
| v2 | v1 + mum kalıpları | %52,82 | 52,31 |
| v3 | v2 + grafik formasyonları ve KAP haberleri | %51,75 | 52,12 |
| v4 | v3 + çeyreklik bilanço | %51,70 | 52,04 |

Hisseler bugünkü BIST 100 listesinden seçildiği için geçmiş sonuçlar olduğundan iyi görünebilir. Güven aralıkları, canlı sonuçlar ve diğer sınırlılıklar [akademik raporda](docs/akademik-rapor.md), başarısızlar dahil bütün denemeler [deney günlüğünde](docs/deney-gunlugu.md).

## Canlı test nasıl işliyor?

- Her işlem günü akşamı GitHub Actions dört modelle 100 hisse için tahmin yazar. Son süre ertesi sabah 09:55'tir; kaçırılan gün sonradan doldurulmaz.
- Modeller dondurulmuştur. Model dosyasının parmak izi değişirse tahmin üretilmez.
- Tahmin dosyaları SHA-256 zinciriyle birbirine bağlanır ve commit'lenir. Zincir, kayıtta sonradan yapılan değişikliği gösterir; depo sahibinden bağımsız bir zaman damgası değildir.
- Süresi dolan bir günün kaydı eksikse iş kırmızı olur. Bu denetim 04.01.2027'de başlar. Testin ilk haftalarında teknik nedenlerle kaçırılan günler vardır.
- v1-v4'ün düzenli yeniden eğitilen 16 kopyası ayrı bir deneme olarak izlenir.

Kayıtları kendiniz doğrulamak için: `python -m src.ileri_test.gunluk --dogrula`

## Kurulum

Python 3.12 gerekir.

```bash
git clone https://github.com/elifnurbektastr-crypto/bist_asistan.git
cd bist_asistan
python -m venv .venv
.venv\Scripts\activate                 # Windows
pip install -r requirements.txt
python -m src.data.guncelle            # fiyat verisini indirir
streamlit run app/streamlit_app.py
```

API anahtarları isteğe bağlıdır; adları `.env.example` dosyasındadır. Testler: `pip install pytest`, sonra `pytest`.

## Klasörler

| Klasör | İçerik |
|---|---|
| `src/data` | fiyat, KAP, temettü ve makro veri; önbellek ve kalite kontrolü |
| `src/features`, `src/models` | özellikler, eğitim ve değerlendirme |
| `src/backtest` | backtest motoru, stratejiler ve ölçüler |
| `src/ileri_test` | günlük tahmin, kayıt zinciri, süre denetimi, raporlar |
| `app` | Streamlit arayüzü; `admin_app.py` yalnız yerel bilgisayarda açılır |
| `ileri_test` | canlı testin kayıtları |
| `docs` | akademik rapor, günlükler ve deneyler |

## Lisans ve kaynaklar

Kod [MIT lisansıyla](LICENSE) paylaşılır. Fiyat (Yahoo Finance), KAP, bilanço (İş Yatırım) ve TCMB verileri kendi kaynaklarının koşullarına tabidir. Geçmiş KAP bildirimleri Ozan Mart'ın [kap](https://github.com/ozanmart/kap) paketiyle (MIT) toplandı; bildirim metnini ayıklayan fonksiyon da ondan uyarlandı: [THIRD_PARTY_LICENSES](THIRD_PARTY_LICENSES).

Kodun ve metinlerin yazımında yapay zekâ aracı (Claude) kullanıldı; araştırma kararlarını geliştirici verdi.
