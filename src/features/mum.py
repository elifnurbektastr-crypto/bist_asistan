"""Mum (candlestick) özellikleri: gövde, gölgeler, açılış boşluğu ve bilinen mum kalıpları.

t günündeki her değer yalnız t kapanışına kadarki veriyi kullanır. Yönlü kalıplarda +1 boğa, −1 ayı, 0 yok.
v2 modeli bu tanımlarla donduruldu: değiştirilirse ileri testteki v2 tahminleri anlamını yitirir
(tests/test_v2.py bilinen değerlerle kontrol eder).
"""

import numpy as np
import pandas as pd

YONLU = ["cekic_asili", "kayan_ters", "yutan", "harami", "delen_bulut", "yildiz", "uc_asker_karga", "marubozu"]
MUM_OZELLIKLERI = ["govde", "ust_golge", "alt_golge", "aralik_atr", "bosluk_atr", "govde_1", "govde_2", "seri", "doji",
                   *YONLU, "mum_net_5"]


def atr(yuksek: pd.Series, dusuk: pd.Series, kapanis: pd.Series, pencere: int = 14) -> pd.Series:
    """Ortalama gerçek aralık: mumların büyüklüğünü hissenin olağan oynaklığına göre ölçmek için."""
    onceki = kapanis.shift(1)
    return pd.concat([yuksek - dusuk, (yuksek - onceki).abs(), (dusuk - onceki).abs()], axis=1).max(axis=1).rolling(pencere).mean()


def mum_ozellikleri(d: pd.DataFrame) -> pd.DataFrame:
    """Tek hissenin düzeltilmiş fiyatlarından mum özellikleri."""
    a, h, l, k = (d[f"duz_{x}"] for x in ("acilis", "yuksek", "dusuk", "kapanis")); r = h - l; R = r.where(r > 0); at = atr(h, l, k)
    o = pd.DataFrame(index=d.index); g = k - a; b = g.abs()
    o["govde"], o["ust_golge"], o["alt_golge"] = (g / R).fillna(0), ((h - np.maximum(a, k)) / R).fillna(0), ((np.minimum(a, k) - l) / R).fillna(0)
    o["aralik_atr"], o["bosluk_atr"] = r / at, (a - k.shift(1)) / at
    o["govde_1"], o["govde_2"] = o.govde.shift(1), o.govde.shift(2)
    y = np.sign(k.diff()); o["seri"] = (y.groupby((y != y.shift()).cumsum()).cumcount() + 1).clip(upper=8) * y
    uzun, kucuk = b > .6 * at.shift(1), b < .3 * at.shift(1); trend = np.sign(k.shift(1) / k.shift(6) - 1)      # mumdan önceki 5 günün yönü
    a1, k1, g1, b1 = a.shift(1), k.shift(1), g.shift(1), b.shift(1); uzun1, kucuk1 = uzun.shift(1, fill_value=False), kucuk.shift(1, fill_value=False)
    o["doji"] = ((b <= .1 * r) & (r > .5 * at)).astype(float)
    cek = (o.alt_golge >= .6) & (o.ust_golge <= .15) & (o.govde.abs() <= .35); ters = (o.ust_golge >= .6) & (o.alt_golge <= .15) & (o.govde.abs() <= .35)
    isr = lambda boga, ayi: boga.astype(float) - ayi.astype(float)
    o["cekic_asili"], o["kayan_ters"] = isr(cek & (trend < 0), cek & (trend > 0)), isr(ters & (trend < 0), ters & (trend > 0))
    o["yutan"] = isr((g1 < 0) & (g > 0) & (a <= k1) & (k >= a1) & (b > b1) & (trend < 0), (g1 > 0) & (g < 0) & (a >= k1) & (k <= a1) & (b > b1) & (trend > 0))
    ic = (np.maximum(a, k) <= np.maximum(a1, k1)) & (np.minimum(a, k) >= np.minimum(a1, k1)) & uzun1 & (b < .5 * b1)
    o["harami"] = isr(ic & (g1 < 0) & (trend < 0), ic & (g1 > 0) & (trend > 0)); orta = (a1 + k1) / 2
    o["delen_bulut"] = isr(uzun1 & (g1 < 0) & (a < k1) & (k > orta) & (k < a1) & (trend < 0), uzun1 & (g1 > 0) & (a > k1) & (k < orta) & (k > a1) & (trend > 0))
    g2, o2 = g.shift(2), ((a + k) / 2).shift(2); uzun2 = uzun.shift(2, fill_value=False)
    o["yildiz"] = isr(uzun2 & (g2 < 0) & kucuk1 & (g > 0) & (k > o2), uzun2 & (g2 > 0) & kucuk1 & (g < 0) & (k < o2))
    u3 = lambda s: s & s.shift(1, fill_value=False) & s.shift(2, fill_value=False)
    o["uc_asker_karga"] = isr(u3((o.govde > .5) & (k > k1)), u3((o.govde < -.5) & (k < k1)))
    o["marubozu"] = isr((o.govde > .9) & uzun, (o.govde < -.9) & uzun)
    o["mum_net_5"] = o[YONLU].sum(axis=1).rolling(5).sum()
    return o[MUM_OZELLIKLERI].astype(float)
