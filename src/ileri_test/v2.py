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
from src.ileri_test import kayit, sonuc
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


def dondur(tablo: pd.DataFrame, son_egitim_gunu: str, dizin: Path = DIZIN) -> dict:
    """v1'in eğitim döneminin aynısıyla eğitir ve parmak izini yazar. Zaten dondurulmuşsa hata verir."""
    surum_dosyasi = dizin / "model_surumu.json"
    if surum_dosyasi.exists():
        raise FileExistsError(f"v2 zaten dondurulmuş: {surum_dosyasi}")
    tarih = tablo.index.get_level_values("tarih")
    egitim = tablo[tablo["hedef_yon"].notna() & tablo["getiri_60"].notna() & (tarih <= pd.Timestamp(son_egitim_gunu))]
    with _ozellik_seti(OZELLIKLER):
        ortak, ozel = train.ince_ayar_modelleri(egitim, "hedef_yon")
    yol = dizin / "model" / "model_v2.joblib"
    yol.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"ortak": ortak, "ozel": ozel, "ozellikler": OZELLIKLER}, yol, compress=3)
    bilgi = {"surum": "v2", "model": "lightgbm_ince_ayar + mum", "dosya": yol.name, "sha256": kayit.dosya_hash(yol),
             "egitim_son_tarih": str(egitim.index.get_level_values("tarih").max().date()), "egitim_satir": len(egitim),
             "hisseye_ozel_model": len(ozel), "ozellikler": OZELLIKLER, "guclu_sinyal_esigi": predict.GUVEN_ESIGI,
             "olusturma": pd.Timestamp.now(tz=config.SAAT_DILIMI).isoformat(timespec="seconds")}
    surum_dosyasi.write_text(json.dumps(bilgi, ensure_ascii=False, indent=2), encoding="utf-8")
    return bilgi


def yukle(dizin: Path = DIZIN) -> tuple[dict, dict]:
    bilgi = json.loads((dizin / "model_surumu.json").read_text(encoding="utf-8"))
    yol = dizin / "model" / bilgi["dosya"]
    if kayit.dosya_hash(yol) != bilgi["sha256"]:
        raise ModelDegisti(f"{yol} değişmiş; v2 ileri testi bu modelle devam edemez.")
    model = joblib.load(yol)
    if model["ozellikler"] != OZELLIKLER:
        raise ModelDegisti("Koddaki özellik listesi dondurulmuş v2 modelininkinden farklı.")
    return model, bilgi


def tahmin_uret(model: dict, bilgi: dict, gun: pd.DataFrame, kapanis: pd.Series) -> pd.DataFrame:
    with _ozellik_seti(OZELLIKLER):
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


def _gunluk_auc(g: pd.DataFrame) -> float:
    """O gün, yükselen bir hisseye düşenden yüksek olasılık verme oranı (0,5 = yazı tura)."""
    yukselen = g["gercek_yon"] == 1
    p, n = yukselen.sum(), (~yukselen).sum()
    return (g["yukselis_olasiligi"].rank()[yukselen].sum() - p * (p + 1) / 2) / (p * n) if p and n else np.nan


def karsilastir(v1_t: pd.DataFrame, v2_t: pd.DataFrame | None, veri: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """İki modelin, ikisinin de tahmin ettiği gün-hisselerde karşılaştırması: ilk satır toplam, altında günler."""
    sutunlar = ["tahmin_gunu", "durum", "hisse", "v1_isabet", "v2_isabet", "hep_yukselir_isabet", "v1_siralama_gucu", "v2_siralama_gucu",
                "v1_guclu_al_sayisi", "v2_guclu_al_sayisi", "v1_guclu_al_getiri", "v2_guclu_al_getiri"]
    if v2_t is None or v2_t.empty or v1_t.empty:
        return pd.DataFrame(columns=sutunlar)
    anahtar = ["tahmin_tarihi", "kod"]
    ortak = v1_t[anahtar].merge(v2_t[anahtar])
    s = {ad: sonuc.sonuclari_hesapla(t.merge(ortak), veri).sort_values(anahtar) for ad, t in (("v1", v1_t), ("v2", v2_t))}

    def satir(ad, durum, maske):
        g = {m: t[maske(t)] for m, t in s.items()}
        r = {"tahmin_gunu": ad, "durum": durum, "hisse": len(g["v1"]), "hep_yukselir_isabet": g["v1"]["gercek_yon"].mean()}
        for m, t in g.items():
            guclu = t[t["sinyal"] == "güçlü al"]
            r |= {f"{m}_isabet": t["model_dogru"].mean(), f"{m}_guclu_al_sayisi": len(guclu), f"{m}_guclu_al_getiri": guclu["gerceklesen_getiri"].mean(),
                  f"{m}_siralama_gucu": np.nanmean(a) if (a := [_gunluk_auc(x) for _, x in t.groupby("tahmin_tarihi")]) and not np.isnan(a).all() else np.nan}
        return r

    tamam = s["v1"].groupby("tahmin_tarihi")["durum"].agg(lambda x: (x == "tamamlandı").all())
    bitti = tamam.index[tamam]
    satirlar = [satir("TOPLAM", f"{len(bitti)} gün tamamlandı", lambda t: t["tahmin_tarihi"].isin(bitti))] if len(bitti) else []
    satirlar += [satir(f"{g:%Y-%m-%d}", "tamamlandı" if tamam[g] else "bekliyor", lambda t, g=g: t["tahmin_tarihi"] == g)
                 for g in sorted(tamam.index, reverse=True)]
    for r in satirlar:
        if r["durum"] == "bekliyor":   # bir kısmı sonuçlanmış gün yanıltıcı olur
            r.update({k: np.nan for k in r if k.endswith(("isabet", "gucu", "getiri"))})
    return pd.DataFrame(satirlar)[sutunlar]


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
