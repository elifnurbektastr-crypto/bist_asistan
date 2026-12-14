"""v3 ileri testi: v1 özellikleri + mumlar + grafik formasyonları + KAP haber etiketleri. v1 ve v2'nin YANINDA çalışır.

Haber arşivi 2020'de başladığı için eğitim 2020-04'ten başlar (öncesi boş olsaydı model "dönem"i öğrenirdi); eğitim sonu v1 ile aynı.
Tahmin, o günün 19:35'ine kadarki haberler eksiksiz toplanmadan yapılmaz; toplanamazsa sonraki denemeye kalır.
Süre kuralı ve parmak izi zinciri v1 ile aynıdır; kaçan gün sonradan doldurulmaz.
"""

import json
import logging
from pathlib import Path

import pandas as pd

from src import config
from src.data import cache, kap
from src.features.formasyon import FORMASYON_OZELLIKLERI, formasyon_ozellikleri
from src.features.haber import HABER_OZELLIKLERI, KESIM, haber_ozellikleri
from src.ileri_test import kayit, v2

log = logging.getLogger("ileri_test")
DIZIN = kayit.IT_DIZINI / "v3"
OZELLIKLER = [*v2.OZELLIKLER, *FORMASYON_OZELLIKLERI, *HABER_OZELLIKLERI]
ILK_EGITIM = "2020-04-01"
GECMIS = DIZIN / "haber_gecmisi.csv"      # canlı toplama başlamadan önceki son ayların kural etiketleri
GECMIS_BASI = "2026-08-01"                # özellikler en çok 60 işlem günü geriye bakar
SABAH = 7                                 # ertesi sabah bu saatten sonra, metni alınamayan haber beklenmez


def takvim_bul(veri: dict[str, pd.DataFrame]) -> pd.DatetimeIndex:
    """Hisselerin çoğunun işlem gördüğü günler."""
    n = pd.concat([pd.Series(1, index=df.index) for df in veri.values()]).groupby(level=0).sum()
    return pd.DatetimeIndex(n.index[n > 0.2 * len(veri)])


def tablo_olustur(veri, endeks, kur, makro, haberler: pd.DataFrame, haber_basi) -> pd.DataFrame:
    """v2 tablosu + formasyon + haber sütunları."""
    t = v2.tablo_olustur(veri, endeks, kur, makro)
    f = pd.concat({s.replace(".IS", ""): formasyon_ozellikleri(df) for s, df in veri.items()}, names=["kod", "tarih"])
    h = haber_ozellikleri(haberler, takvim_bul(veri), [s.replace(".IS", "") for s in veri], haber_basi)
    return t.join(f.swaplevel()).join(h)


def canli_haberler(gecmis: Path = GECMIS) -> pd.DataFrame:
    """Depodaki geçmiş + bulutta toplanan haberler; yalnız kuralla etiketlenenler."""
    t = pd.read_csv(gecmis, parse_dates=["zaman"])
    c = kap.oku()
    if c is not None:
        t = pd.concat([t, c.loc[c["durum"] == "etiketlendi", t.columns]], ignore_index=True)
    return t.drop_duplicates(["kap_no", "kod"])


def haber_hazir_mi(tarih: pd.Timestamp, simdi: pd.Timestamp) -> str:
    """Boş metin: hazır. Değilse beklemenin nedeni."""
    kesim = pd.Timestamp(tarih).normalize() + KESIM
    kontrol, t = kap.son_kontrol(), kap.oku()
    if kontrol is None or t is None or kontrol < kesim:
        return f"KAP listesi {kesim:%d.%m %H:%M} sonrasında henüz alınmadı"
    bekleyen = int(((t["durum"] == "bekliyor") & (t["zaman"] <= kesim)).sum())
    simdi = simdi.tz_localize(None)
    if bekleyen and not (simdi.normalize() > kesim.normalize() and simdi.hour >= SABAH):
        return f"{bekleyen} haberin metni bekleniyor"
    return ""


def gunluk_kaydet(veri, endeks, kur, tarih: pd.Timestamp, dizin: Path = DIZIN, simdi: pd.Timestamp | None = None) -> Path | None:
    """O günün v3 tahmini. Zaten kayıtlıysa, süresi dolduysa ya da haberler eksikse None."""
    zincir = kayit.zinciri_oku(dizin)
    simdi = simdi or pd.Timestamp.now(tz=config.SAAT_DILIMI)
    if (len(zincir) and zincir["tarih"].iloc[-1] >= f"{tarih:%Y-%m-%d}") or simdi > kayit.son_gecerli_zaman(tarih):
        return None
    if neden := haber_hazir_mi(tarih, simdi):
        log.warning("v3 tahmini bekliyor: %s.", neden)
        return None
    model, bilgi = v2.yukle(dizin, OZELLIKLER)
    tablo = tablo_olustur(veri, endeks, kur, cache.oku("evds", "makro"), canli_haberler(dizin / GECMIS.name), GECMIS_BASI)
    gun = tablo.xs(tarih, level="tarih", drop_level=False)
    gun = gun[gun["getiri_60"].notna()].droplevel("tarih")
    gun.index = pd.MultiIndex.from_arrays([gun.index], names=["kod"])
    kapanis = pd.Series({s.replace(".IS", ""): df["kapanis"].iloc[-1] for s, df in veri.items()})
    tahmin = v2.tahmin_uret(model, bilgi, gun, kapanis)
    ek = gun[["haber_net_5", "haber_sayisi_5", "haber_bugun"]].reset_index()   # hangi haber bilgisiyle tahmin yapıldığı da kayda girer
    return kayit.tahmin_kaydet(tahmin.merge(ek, on="kod"), tarih, bilgi["surum"], simdi=simdi, dizin=dizin)


def dondur(veri, endeks, kur, makro, haberler: pd.DataFrame, dizin: Path = DIZIN) -> dict:
    """Bir kez: haberler = 2020'den bu yana kuralla etiketlenmiş bildirimler (kap_no, kod, zaman, etiket)."""
    v1 = json.loads(v2.V1_SURUM.read_text(encoding="utf-8"))
    return v2.dondur(tablo_olustur(veri, endeks, kur, makro, haberler, "2020-01-01"), v1["egitim_son_tarih"], dizin, "v3", OZELLIKLER,
                     "lightgbm_ince_ayar + mum + formasyon + haber", ILK_EGITIM)


def tahminler(dizin: Path = DIZIN) -> pd.DataFrame:
    return kayit.tum_tahminler(dizin)


def dogrula(dizin: Path = DIZIN) -> list[str]:
    return [f"[v3] {s}" for s in kayit.dogrula(dizin, turler=("tahmin",))]
