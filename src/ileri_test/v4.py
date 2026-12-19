"""v4 ileri testi: v3 özellikleri + çeyreklik bilançolardan 11 temel analiz özelliği. v1, v2 ve v3'ün YANINDA çalışır.

Eğitim dönemi v3 ile aynı (2020-04 → v1'in eğitim sonu); tek fark temel özelliklerdir (src/features/temel.py).
Bir çeyreğin rakamları KAP'ta o dönemin 'Finansal Rapor' bildirimi yayınlandığı andan itibaren kullanılır.

Veriler depoda, herkes görebilsin diye:
  ileri_test/v4/temel/kalemler.csv  İş Yatırım mali tablolarından yalnız kullanılan kalemler (TL, yıl başından birikimli)
  ileri_test/v4/temel/yayinlar.csv  KAP 'Finansal Rapor' bildirimlerinin yayın zamanı (hisse, yıl, dönem)
Yeni bir çeyrek raporu KAP'ta görülünce o hisse için İş Yatırım'dan yalnız o yıl istenir (tek tek, 3-5 sn arayla).
Rapor henüz gelmediyse ya da istek başarısız olursa eldeki son çeyrekle devam edilir; ertesi akşam yeniden denenir.

Süre kuralı ve parmak izi zinciri v1 ile aynıdır; kaçan gün sonradan doldurulmaz.
Dondurma (bir kez): python -m src.ileri_test.v4 --dondur HABER_ETIKETLERI.parquet
"""

import argparse
import json
import logging
import random
import time
from pathlib import Path

import httpx
import pandas as pd

from src import config
from src.data import cache, kap
from src.features import temel
from src.ileri_test import kayit, v2, v3

log = logging.getLogger("ileri_test")
DIZIN = kayit.IT_DIZINI / "v4"
TEMEL_DIZIN = DIZIN / "temel"
OZELLIKLER = [*v3.OZELLIKLER, *temel.OZELLIKLER]
KALEM_KODLARI = sorted(set(temel.KOD.values()) | set(temel.BANKA_KOD.values()))
ISY_URL = "https://www.isyatirim.com.tr/_layouts/15/IsYatirim.Website/Common/Data.aspx/MaliTablo"
EN_COK_ISTEK = 30


def temel_oku(dizin: Path = TEMEL_DIZIN) -> tuple[pd.DataFrame, pd.DataFrame]:
    kalemler = pd.read_csv(dizin / "kalemler.csv", dtype={"kalem": str})
    yayinlar = pd.read_csv(dizin / "yayinlar.csv", parse_dates=["zaman"])
    return kalemler, yayinlar


def temel_tablo(veri: dict[str, pd.DataFrame], makro: pd.DataFrame, dizin: Path = TEMEL_DIZIN) -> pd.DataFrame:
    """(tarih, kod) indeksli temel özellikler; bilançosu olmayan hisse boş kalır."""
    kalemler, yayinlar = temel_oku(dizin)
    tufe = makro["tufe"].dropna()
    o = {}
    for s, df in veri.items():
        kod = s.replace(".IS", "")
        b = kalemler[kalemler["kod"] == kod].drop(columns="kod")
        if len(b):
            o[kod] = temel.temel_ozellikler(kod, df, b, yayinlar, tufe)
    return pd.concat(o, names=["kod", "tarih"]).swaplevel().sort_index()


def tablo_olustur(veri, endeks, kur, makro, haberler: pd.DataFrame, haber_basi, dizin: Path = TEMEL_DIZIN) -> pd.DataFrame:
    """v3 tablosu + temel sütunlar."""
    return v3.tablo_olustur(veri, endeks, kur, makro, haberler, haber_basi).join(temel_tablo(veri, makro, dizin))


# --- Yeni çeyrek raporları -------------------------------------------------------------------------------------------

def _sonraki_donem(yil: int, ay: int) -> tuple[int, int]:
    return (yil + 1, 3) if ay == 12 else (yil, ay + 3)


def isy_yil(kod: str, grup: str, yil: int, istemci=httpx.get) -> list[dict]:
    """İş Yatırım'dan bir hissenin bir yılının dört çeyreği (kalem kodu, değerler)."""
    p = {"companyCode": kod, "exchange": "TRY", "financialGroup": grup}
    for i, ay in enumerate((3, 6, 9, 12), 1):
        p[f"year{i}"], p[f"period{i}"] = yil, ay
    c = istemci(ISY_URL, params=p, timeout=60, headers={"User-Agent": "Mozilla/5.0"})
    c.raise_for_status()
    return c.json().get("value") or []


def yeni_raporlar(haberler: pd.DataFrame | None, kalemler: pd.DataFrame, yayinlar: pd.DataFrame) -> list[tuple[str, int, int, pd.Timestamp]]:
    """KAP'ta görülen ama kalemler.csv'de olmayan çeyrek raporları: (kod, yıl, ay, yayın zamanı).

    Raporlar sırayla gelir: bir hissenin bilinen son döneminden sonraki çeyrek, o çeyrek bittikten sonra yayınlanan
    ilk 'Finansal Rapor' bildirimiyle eşleşir. Daha önceki dönemlere ait düzeltmeler yok sayılır.
    """
    if haberler is None or not len(haberler):
        return []
    fr = haberler[haberler["baslik"].fillna("").str.startswith("Finansal Rapor")]
    cik = []
    for kod, g in fr.groupby("kod"):
        k = kalemler[kalemler["kod"] == kod]
        if not len(k):
            continue
        son = k[["yil", "ay"]].drop_duplicates().sort_values(["yil", "ay"]).iloc[-1]
        yil, ay = _sonraki_donem(int(son["yil"]), int(son["ay"]))
        donem_sonu = pd.Timestamp(yil, ay, 1) + pd.offsets.MonthEnd(0)
        sonra = g.loc[g["zaman"] > donem_sonu + pd.Timedelta(days=1), "zaman"]
        if len(sonra):
            cik.append((kod, yil, ay, sonra.min()))
    return sorted(cik, key=lambda x: x[3])


def temel_guncelle(dizin: Path = TEMEL_DIZIN, haberler: pd.DataFrame | None = None, istemci=httpx.get,
                   uyu=time.sleep, en_cok: int = EN_COK_ISTEK) -> int:
    """Yeni çeyrek raporlarını ekler; eklenen dönem sayısını döner. Hata olursa kalanı ertesi denemeye bırakır."""
    kalemler, yayinlar = temel_oku(dizin)
    haberler = kap.oku() if haberler is None else haberler
    eklenen, istek = 0, 0
    for kod, yil, ay, zaman in yeni_raporlar(haberler, kalemler, yayinlar):
        if istek >= en_cok:
            break
        grup = kalemler.loc[kalemler["kod"] == kod, "grup"].iloc[-1]
        if istek:
            uyu(random.uniform(3, 5))
        istek += 1
        try:
            satirlar = isy_yil(kod, grup, yil, istemci)
        except (httpx.HTTPError, ValueError) as hata:
            log.warning("v4: %s %d/%d bilançosu alınamadı (%s); ertesi denemeye kaldı.", kod, ay, yil, hata)
            break
        j = (3, 6, 9, 12).index(ay) + 1
        yeni = [{"kod": kod, "yil": yil, "ay": ay, "kalem": x["itemCode"], "deger": float(x[f"value{j}"]), "grup": grup}
                for x in satirlar if x.get("itemCode") in KALEM_KODLARI and x.get(f"value{j}") not in (None, "")]
        if not any(r["kalem"] == "3Z" for r in yeni):
            log.info("v4: %s %d/%d raporu KAP'ta var ama İş Yatırım'da henüz yok.", kod, ay, yil)
            continue
        kalemler = pd.concat([kalemler, pd.DataFrame(yeni)], ignore_index=True)
        yayinlar = pd.concat([yayinlar, pd.DataFrame([{"kod": kod, "yil": yil, "donem": ay // 3, "zaman": zaman}])],
                             ignore_index=True)
        eklenen += 1
        log.info("v4: %s %d/%d bilançosu eklendi (KAP %s).", kod, ay, yil, f"{zaman:%d.%m %H:%M}")
    if eklenen:
        kalemler.to_csv(dizin / "kalemler.csv", index=False)
        yayinlar.to_csv(dizin / "yayinlar.csv", index=False)
    return eklenen


# --- Günlük tahmin ----------------------------------------------------------------------------------------------------

def gunluk_kaydet(veri, endeks, kur, tarih: pd.Timestamp, dizin: Path = DIZIN, simdi: pd.Timestamp | None = None,
                  temel_dizin: Path = TEMEL_DIZIN) -> Path | None:
    """O günün v4 tahmini. Zaten kayıtlıysa, süresi dolduysa ya da haberler eksikse None."""
    zincir = kayit.zinciri_oku(dizin)
    simdi = simdi or pd.Timestamp.now(tz=config.SAAT_DILIMI)
    if (len(zincir) and zincir["tarih"].iloc[-1] >= f"{tarih:%Y-%m-%d}") or simdi > kayit.son_gecerli_zaman(tarih):
        return None
    if neden := v3.haber_hazir_mi(tarih, simdi):
        log.warning("v4 tahmini bekliyor: %s.", neden)
        return None
    try:
        temel_guncelle(temel_dizin)
    except Exception:
        log.exception("v4: yeni bilançolar kontrol edilemedi; eldeki son çeyreklerle devam.")
    model, bilgi = v2.yukle(dizin, OZELLIKLER)
    tablo = tablo_olustur(veri, endeks, kur, cache.oku("evds", "makro"), v3.canli_haberler(v3.DIZIN / v3.GECMIS.name),
                          v3.GECMIS_BASI, temel_dizin)
    gun = tablo.xs(tarih, level="tarih", drop_level=False)
    gun = gun[gun["getiri_60"].notna()].droplevel("tarih")
    gun.index = pd.MultiIndex.from_arrays([gun.index], names=["kod"])
    kapanis = pd.Series({s.replace(".IS", ""): df["kapanis"].iloc[-1] for s, df in veri.items()})
    tahmin = v2.tahmin_uret(model, bilgi, gun, kapanis)
    ek = gun[["haber_net_5", "rapor_gun"]].reset_index()   # hangi haber ve bilanço bilgisiyle tahmin yapıldığı da kayda girer
    return kayit.tahmin_kaydet(tahmin.merge(ek, on="kod"), tarih, bilgi["surum"], simdi=simdi, dizin=dizin)


def dondur(veri, endeks, kur, makro, haberler: pd.DataFrame, dizin: Path = DIZIN, temel_dizin: Path = TEMEL_DIZIN) -> dict:
    """Bir kez: haberler = 2020'den bu yana kuralla etiketlenmiş bildirimler (kap_no, kod, zaman, etiket)."""
    v1 = json.loads(v2.V1_SURUM.read_text(encoding="utf-8"))
    return v2.dondur(tablo_olustur(veri, endeks, kur, makro, haberler, "2020-01-01", temel_dizin), v1["egitim_son_tarih"],
                     dizin, "v4", OZELLIKLER, "lightgbm_ince_ayar + mum + formasyon + haber + temel", v3.ILK_EGITIM)


def tahminler(dizin: Path = DIZIN) -> pd.DataFrame:
    return kayit.tum_tahminler(dizin)


def dogrula(dizin: Path = DIZIN) -> list[str]:
    return [f"[v4] {s}" for s in kayit.dogrula(dizin, turler=("tahmin",))]


def main() -> None:
    ayr = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ayr.add_argument("--dondur", metavar="HABER_ETIKETLERI", required=True, help="2020'den bu yana kural etiketleri (parquet)")
    arg = ayr.parse_args()
    from src.models import deney
    veri, endeks, kur, makro = deney.onbellekten_veri()
    bilgi = dondur(deney.model_evreni(veri), endeks, kur, makro, pd.read_parquet(arg.dondur))
    print({k: v for k, v in bilgi.items() if k != "ozellikler"})


if __name__ == "__main__":
    main()
