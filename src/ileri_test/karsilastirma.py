"""İleri testteki modellerin (v1, v2, v3, v4) yan yana sonuçları.

TOPLAM satırı yalnız bütün modellerin tahmin ettiği ve sonucu tamamen belli olan günleri kullanır; böylece karşılaştırma adildir.
"""

import numpy as np
import pandas as pd

from src.ileri_test import sonuc

OLCULER = ["isabet", "siralama_gucu", "guclu_al_sayisi", "guclu_al_getiri"]


def gunluk_auc(g: pd.DataFrame) -> float:
    """O gün, yükselen bir hisseye düşenden yüksek olasılık verme oranı (0,5 = yazı tura)."""
    yukselen = g["gercek_yon"] == 1
    p, n = yukselen.sum(), (~yukselen).sum()
    return (g["yukselis_olasiligi"].rank()[yukselen].sum() - p * (p + 1) / 2) / (p * n) if p and n else np.nan


def _olc(t: pd.DataFrame, bitti: bool) -> dict:
    guclu = t[t["sinyal"] == "güçlü al"]
    auc = pd.Series([gunluk_auc(x) for _, x in t.groupby("tahmin_tarihi")], dtype=float) if bitti else pd.Series(dtype=float)
    return {"isabet": t["model_dogru"].mean() if bitti else np.nan, "siralama_gucu": auc.mean(), "guclu_al_sayisi": len(guclu),
            "guclu_al_getiri": guclu["gerceklesen_getiri"].mean() if bitti else np.nan}


def tablo(modeller: dict[str, pd.DataFrame], veri: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """İlk satır TOPLAM, altında günler (yeniden eskiye). En az iki modelin tahmin ettiği günler listelenir."""
    modeller = {ad: t for ad, t in modeller.items() if t is not None and len(t)}
    sutunlar = ["tahmin_gunu", "durum", "hisse", "hep_yukselir_isabet", *(f"{ad}_{o}" for o in OLCULER for ad in modeller)]
    if len(modeller) < 2:
        return pd.DataFrame(columns=sutunlar)
    gun_say = pd.concat([pd.Series(t["tahmin_tarihi"].unique()) for t in modeller.values()]).value_counts()
    gunler = sorted(gun_say.index[gun_say >= 2], reverse=True)
    s = {ad: sonuc.sonuclari_hesapla(t[t["tahmin_tarihi"].isin(gunler)].reset_index(drop=True), veri) for ad, t in modeller.items()}

    def satir(ad, durum, secili: list, bitti: bool) -> dict:
        p = {m: x for m, t in s.items() if len(x := t[t["tahmin_tarihi"].isin(secili)])}
        ilk = next(iter(p.values()))
        r = {"tahmin_gunu": ad, "durum": durum, "hisse": len(ilk), "hep_yukselir_isabet": ilk["gercek_yon"].mean() if bitti else np.nan}
        return r | {f"{m}_{o}": d for m, t in p.items() for o, d in _olc(t, bitti).items()}

    tamam = {g: all((t.loc[t["tahmin_tarihi"] == g, "durum"] == "tamamlandı").all() for t in s.values()) for g in gunler}
    ortak = [g for g in gunler if tamam[g] and gun_say[g] == len(modeller)]
    satirlar = [satir("TOPLAM", f"{len(ortak)} gün tamamlandı", ortak, True)] if ortak else []
    satirlar += [satir(f"{g:%Y-%m-%d}", "tamamlandı" if tamam[g] else "bekliyor", [g], tamam[g]) for g in gunler]
    return pd.DataFrame(satirlar).reindex(columns=sutunlar)
