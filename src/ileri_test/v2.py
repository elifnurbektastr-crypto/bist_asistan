"""v2 ileri testi: v1 özellikleri + mum özellikleri. v1'in YANINDA çalışır, onun kaydına dokunmaz.

v1 ile aynı mimari, ayarlar ve eğitim dönemi; tek fark 18 mum özelliğidir. Böylece iki model arasındaki fark
mumların katkısını ölçer. Kayıtlar ileri_test/v2/ altında, kendi parmak izi zincirindedir; süre kuralı aynıdır
(ertesi seans açılışına kadar) ve kaçan gün sonradan doldurulmaz.

Dondurma (bir kez): python -m src.ileri_test.v2 --dondur
"""

import argparse
import json
from contextlib import contextmanager
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from src import config
from src.data import cache
from src.features.indicators import HISSE_OZELLIKLERI, veri_seti_olustur
from src.features.mum import MUM_OZELLIKLERI, mum_ozellikleri
from src.ileri_test import kayit
from src.ileri_test.model import SURUM_DOSYASI as V1_SURUM, ModelDegisti
from src.models import predict, train

DIZIN = kayit.IT_DIZINI / "v2"
OZELLIKLER = [*HISSE_OZELLIKLERI, *MUM_OZELLIKLERI]


@contextmanager
def _ozellik_seti(ozellikler: list[str]):
    """train modülü özellik listesini modül değişkeninden okur; yalnız bu blok içinde v2 listesi kullanılır."""
    eski = train.OZELLIKLER
    train.OZELLIKLER = ozellikler
    try:
        yield
    finally:
        train.OZELLIKLER = eski


def tablo_olustur(veri: dict[str, pd.DataFrame], endeks, kur, makro) -> pd.DataFrame:
    """v1 tablosu + mum sütunları."""
    mum = pd.concat({s.replace(".IS", ""): mum_ozellikleri(df) for s, df in veri.items()}, names=["kod", "tarih"])
    return veri_seti_olustur(veri, endeks, kur, makro).join(mum.swaplevel())


def dondur(tablo: pd.DataFrame, son_egitim_gunu: str, dizin: Path = DIZIN, surum: str = "v2", ozellikler: list[str] = OZELLIKLER,
           model_adi: str = "lightgbm_ince_ayar + mum", ilk_egitim_gunu: str | None = None) -> dict:
    """v1'in eğitim döneminin aynısıyla eğitir ve parmak izini yazar. Zaten dondurulmuşsa hata verir."""
    surum_dosyasi = dizin / "model_surumu.json"
    if surum_dosyasi.exists():
        raise FileExistsError(f"{surum} zaten dondurulmuş: {surum_dosyasi}")
    tarih = tablo.index.get_level_values("tarih")
    egitim = tablo[tablo["hedef_yon"].notna() & tablo["getiri_60"].notna() & (tarih <= pd.Timestamp(son_egitim_gunu))]
    if ilk_egitim_gunu:
        egitim = egitim[egitim.index.get_level_values("tarih") >= pd.Timestamp(ilk_egitim_gunu)]
    with _ozellik_seti(ozellikler):
        ortak, ozel = train.ince_ayar_modelleri(egitim, "hedef_yon")
    yol = dizin / "model" / f"model_{surum}.joblib"
    yol.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"ortak": ortak, "ozel": ozel, "ozellikler": ozellikler}, yol, compress=3)
    bilgi = {"surum": surum, "model": model_adi, "dosya": yol.name, "sha256": kayit.dosya_hash(yol),
             "egitim_son_tarih": str(egitim.index.get_level_values("tarih").max().date()), "egitim_satir": len(egitim),
             "hisseye_ozel_model": len(ozel), "ozellikler": ozellikler, "guclu_sinyal_esigi": predict.GUVEN_ESIGI,
             "olusturma": pd.Timestamp.now(tz=config.SAAT_DILIMI).isoformat(timespec="seconds")}
    surum_dosyasi.write_text(json.dumps(bilgi, ensure_ascii=False, indent=2), encoding="utf-8")
    return bilgi


def yukle(dizin: Path = DIZIN, ozellikler: list[str] = OZELLIKLER) -> tuple[dict, dict]:
    bilgi = json.loads((dizin / "model_surumu.json").read_text(encoding="utf-8"))
    yol = dizin / "model" / bilgi["dosya"]
    if kayit.dosya_hash(yol) != bilgi["sha256"]:
        raise ModelDegisti(f"{yol} değişmiş; ileri test bu modelle devam edemez.")
    model = joblib.load(yol)
    if model["ozellikler"] != ozellikler:
        raise ModelDegisti(f"Koddaki özellik listesi dondurulmuş {bilgi['surum']} modelininkinden farklı.")
    return model, bilgi


def tahmin_uret(model: dict, bilgi: dict, gun: pd.DataFrame, kapanis: pd.Series) -> pd.DataFrame:
    with _ozellik_seti(model["ozellikler"]):
        olasilik = train.ince_ayar_tahmin(model["ortak"], model["ozel"], gun)
    kodlar = gun.index.get_level_values("kod")
    return pd.DataFrame({
        "kod": kodlar, "yukselis_olasiligi": olasilik,
        "sinyal": np.where(olasilik > bilgi["guclu_sinyal_esigi"], "güçlü al", np.where(olasilik > 0.5, "zayıf al", "al değil")),
        "kapanis": kapanis.reindex(kodlar).values, "hisseye_ozel_model": [k in model["ozel"] for k in kodlar],
    }).sort_values("kod").reset_index(drop=True)


def gunluk_kaydet(veri: dict[str, pd.DataFrame], endeks, kur, tarih: pd.Timestamp, dizin: Path = DIZIN,
                  simdi: pd.Timestamp | None = None) -> Path | None:
    """O günün v2 tahminini kaydeder. Zaten kayıtlıysa ya da süresi dolduysa None (geriye dönük kayıt yok)."""
    zincir = kayit.zinciri_oku(dizin)
    simdi = simdi or pd.Timestamp.now(tz=config.SAAT_DILIMI)
    if (len(zincir) and zincir["tarih"].iloc[-1] >= f"{tarih:%Y-%m-%d}") or simdi > kayit.son_gecerli_zaman(tarih):
        return None
    model, bilgi = yukle(dizin)
    gun = tablo_olustur(veri, endeks, kur, cache.oku("evds", "makro")).xs(tarih, level="tarih", drop_level=False)
    gun = gun[gun["getiri_60"].notna()].droplevel("tarih")
    gun.index = pd.MultiIndex.from_arrays([gun.index], names=["kod"])
    kapanis = pd.Series({s.replace(".IS", ""): df["kapanis"].iloc[-1] for s, df in veri.items()})
    return kayit.tahmin_kaydet(tahmin_uret(model, bilgi, gun, kapanis), tarih, bilgi["surum"], simdi=simdi, dizin=dizin)


def tahminler(dizin: Path = DIZIN) -> pd.DataFrame:
    return kayit.tum_tahminler(dizin)


def dogrula(dizin: Path = DIZIN) -> list[str]:
    return [f"[v2] {s}" for s in kayit.dogrula(dizin, turler=("tahmin",))]


def main() -> None:
    ayr = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ayr.add_argument("--dondur", action="store_true", required=True)
    ayr.parse_args()
    from src.models import deney
    veri, endeks, kur, makro = deney.onbellekten_veri()
    v1 = json.loads(V1_SURUM.read_text(encoding="utf-8"))
    bilgi = dondur(tablo_olustur(deney.model_evreni(veri), endeks, kur, makro), v1["egitim_son_tarih"])
    print({k: v for k, v in bilgi.items() if k != "ozellikler"}, "| v1 satır:", v1["egitim_satir"])


if __name__ == "__main__":
    main()
