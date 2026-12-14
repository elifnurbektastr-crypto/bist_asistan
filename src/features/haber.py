"""KAP haber etiketlerinden (olumlu/olumsuz/nötr) hisse-gün özellikleri.

19:35 kuralı: 19:35'e kadar yayımlanan haber o günün tahmininde, sonrası ertesi işlem gününde kullanılır.
Yalnız KURALLA etiketlenen haberler sayılır (kâr payı, finansal rapor, ihale, sermaye artırımı, kredi notu): canlıda
serbest metinli haberleri etiketleyecek dil modeli yok ve model, canlıda göremeyeceği bir veriyle eğitilmemeli.
"""

import numpy as np
import pandas as pd

KESIM = pd.Timedelta(hours=19, minutes=35)
SINIR_GUN = 60
HABER_OZELLIKLERI = ["haber_net_5", "haber_net_20", "olumlu_5", "olumsuz_5", "olumlu_20", "olumsuz_20",
                     "haber_sayisi_5", "haber_sayisi_20", "haber_bugun", "son_olumsuzdan_gun"]


def islem_gunune_ata(zaman, takvim: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """İstanbul saatiyle (dilimsiz) yayın zamanı → haberin kullanılabildiği ilk işlem günü; takvimin ötesi NaT."""
    z = pd.DatetimeIndex(pd.to_datetime(zaman)).as_unit("ns")
    gun = z.normalize()
    gun = gun.where(z - gun <= KESIM, gun + pd.Timedelta(days=1))
    tk = pd.DatetimeIndex(takvim).as_unit("ns")
    i = tk.searchsorted(gun)
    return pd.DatetimeIndex([tk[j] if j < len(tk) else pd.NaT for j in i])


def haber_ozellikleri(haberler: pd.DataFrame, takvim: pd.DatetimeIndex, kodlar: list[str], baslangic) -> pd.DataFrame:
    """(tarih, kod) tablosu. haberler: kap_no, kod, zaman, etiket. baslangic: haber arşivinin eksiksiz olduğu ilk gün."""
    tk = pd.DatetimeIndex(takvim).as_unit("ns")
    tk = tk[tk >= pd.Timestamp(baslangic)]
    e = haberler.drop_duplicates(["kap_no", "kod"])
    e = e[e["zaman"] >= pd.Timestamp(baslangic)]
    e = e.assign(gun=islem_gunune_ata(e["zaman"], tk), n=1.0, olumlu=(e["etiket"] == "olumlu") * 1.0,
                 olumsuz=(e["etiket"] == "olumsuz") * 1.0).dropna(subset=["gun"])
    sira = pd.Series(np.arange(len(tk), dtype=float), index=tk)
    parcalar = {}
    for kod in kodlar:
        g = e[e["kod"] == kod].groupby("gun")[["olumlu", "olumsuz", "n"]].sum().reindex(tk, fill_value=0.0)
        o = pd.DataFrame(index=tk)
        for w in (5, 20):
            r = g.rolling(w, min_periods=w).sum().round(6)
            o[f"haber_net_{w}"], o[f"olumlu_{w}"], o[f"olumsuz_{w}"], o[f"haber_sayisi_{w}"] = r["olumlu"] - r["olumsuz"], r["olumlu"], r["olumsuz"], r["n"]
        o["haber_bugun"] = g["olumlu"] - g["olumsuz"]
        son = sira.where(g["olumsuz"] > 0).ffill()
        o["son_olumsuzdan_gun"] = (sira - son).clip(upper=SINIR_GUN).where(son.notna(), np.where(sira >= SINIR_GUN, SINIR_GUN, np.nan))
        parcalar[kod] = o[HABER_OZELLIKLERI]
    return pd.concat(parcalar, names=["kod", "tarih"]).swaplevel().sort_index()
