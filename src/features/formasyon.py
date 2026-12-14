"""Grafik formasyonu özellikleri: destek/direnç, tepe-dip eğimi, ikili dip/tepe, OBO/TOBO, üçgen kırılımı, bayrak.

Bir tepe ya da dip ancak K gün sonra kesinleşmiş sayılır; t günündeki değer yalnız t kapanışına kadarki veriyi kullanır.
Yönlü formasyonlarda +1 boğa, −1 ayı; sinyal kırılımdan sonra TAZE gün sürer. v3 modeli bu tanımlarla donduruldu.
"""

import numpy as np
import pandas as pd

from src.features.mum import atr

YONLU = ["ikili", "obo", "ucgen", "bayrak"]
FORMASYON_OZELLIKLERI = ["direnc_uzaklik", "destek_uzaklik", "tepe_egim", "dip_egim", "zirve_60", "dip_60", *YONLU]
K, TAZE = 5, 5


def formasyon_ozellikleri(d: pd.DataFrame) -> pd.DataFrame:
    """Tek hissenin düzeltilmiş fiyatlarından formasyon özellikleri."""
    h, l, k = (d[f"duz_{x}"] for x in ("yuksek", "dusuk", "kapanis")); at = atr(h, l, k).values; H, L, C = h.values, l.values, k.values; n = len(d)
    tp = (h == h.rolling(2 * K + 1, center=True).max()).values; dp = (l == l.rolling(2 * K + 1, center=True).min()).values
    s = {c: np.full(n, np.nan) for c in FORMASYON_OZELLIKLERI}
    for c in YONLU: s[c][:] = 0.0
    T, D = [], []; son = {c: (-99, 0) for c in YONLU}; kul = {c: None for c in YONLU}
    for t in range(n):
        j = t - K                                             # j'deki uç nokta ancak bugün kesinleşti
        if j >= 0 and tp[j] and (not T or j - T[-1] > 2): T.append(j)
        if j >= 0 and dp[j] and (not D or j - D[-1] > 2): D.append(j)
        A = at[t]
        if not A > 0: continue
        if T: s["direnc_uzaklik"][t] = (H[T[-1]] - C[t]) / A
        if D: s["destek_uzaklik"][t] = (C[t] - L[D[-1]]) / A
        te = de = None
        if len(T) > 1: te = s["tepe_egim"][t] = (H[T[-1]] - H[T[-2]]) / (T[-1] - T[-2]) / A
        if len(D) > 1: de = s["dip_egim"][t] = (L[D[-1]] - L[D[-2]]) / (D[-1] - D[-2]) / A
        def kir(ad, yon, seviye, anahtar):
            """Kapanış seviyeyi bugün ilk kez geçtiyse ve bu yapı daha önce kullanılmadıysa sinyal."""
            if kul[ad] != anahtar and t and (C[t] - seviye) * yon > 0 and (C[t - 1] - seviye) * yon <= 0: son[ad] = (t, yon); kul[ad] = anahtar
        for yon, U, KU, X, KX in ((1, D, L, T, H), (-1, T, H, D, L)):     # +1: dip yapıları (boğa), −1: tepe yapıları (ayı)
            if len(U) > 1 and t - U[-1] <= 30:
                p, q = U[-2], U[-1]; ara = [x for x in X[-8:] if p < x < q]
                if ara and 10 <= q - p <= 60 and abs(KU[p] - KU[q]) <= A:
                    boyun = (max if yon > 0 else min)(KX[x] for x in ara)
                    if abs(boyun - KU[q]) >= 2 * A: kir("ikili", yon, boyun, (yon, p, q))
            if len(U) > 2 and t - U[-1] <= 30:
                p, b, q = U[-3:]; x1, x2 = [x for x in X[-8:] if p < x < b], [x for x in X[-8:] if b < x < q]
                if x1 and x2 and q - p <= 90 and (KU[p] - KU[b]) * yon > A and (KU[q] - KU[b]) * yon > A and abs(KU[p] - KU[q]) <= 1.5 * A:
                    kir("obo", yon, (KX[x1[-1]] + KX[x2[-1]]) / 2, (yon, p, b, q))
        if te is not None and de is not None and de - te > .05 and t - max(T[-1], D[-1]) <= 20 and te <= .03 and de >= -.03:     # daralan yapı
            ust, alt = H[T[-1]] + te * A * (t - T[-1]), L[D[-1]] + de * A * (t - D[-1])
            if ust > alt: kir("ucgen", 1, ust, (T[-1], D[-1])); kir("ucgen", -1, alt, (T[-1], D[-1]))
        if t >= 20:
            dir_, ust, alt = C[t - 6] - C[t - 14], H[t - 5:t].max(), L[t - 5:t].min()                                             # 8 günlük direk + 5 günlük dar bant
            if abs(dir_) > 3.5 * A and ust - alt < .5 * abs(dir_): y = int(np.sign(dir_)); kir("bayrak", y, ust if y > 0 else alt, (y, t // 5))
        for c in YONLU:
            if t - son[c][0] < TAZE: s[c][t] = son[c][1]
    o = pd.DataFrame(s, index=d.index); o["zirve_60"], o["dip_60"] = k / h.rolling(60).max() - 1, k / l.rolling(60).min() - 1
    return o[FORMASYON_OZELLIKLERI].astype(float)
