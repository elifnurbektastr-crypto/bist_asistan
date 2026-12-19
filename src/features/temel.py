"""Çeyreklik mali tablolardan günlük temel analiz özellikleri (point-in-time); v4 ileri testi kullanır.

Bir çeyreğin rakamları, KAP'ta o dönemin 'Finansal Rapor' bildirimi yayınlandığı andan
itibaren kullanılır (19:35'ten sonra gelen rapor ertesi işlem gününe sayılır, v3 haberleriyle aynı).
KAP kaydı bulunamazsa dönem sonu + GECIKME gün sonrası varsayılır (yasal sürelerin üstünde, temkinli).

Gelir tablosu kalemleri yıl başından birikimlidir; son 12 ay (TTM) buradan hesaplanır.
Piyasa değeri = ham kapanış × ödenmiş sermaye × (dönem sonundan sonraki bölünme/bedelsiz oranları).
"""
import numpy as np
import pandas as pd

KESIM = pd.Timedelta(hours=19, minutes=35)
GECIKME = 100
OZELLIKLER = ["kazanc_getirisi", "defter_piyasa", "satis_piyasa", "roe", "net_marj", "borc_ozkaynak",
              "reel_kar_degisim", "reel_satis_buyume", "ceyrek_surpriz", "rapor_gun", "log_piyasa_degeri"]

# Sanayi (XI_29) kalem kodları
KOD = {"kar": "3Z", "satis": "3C", "ozkaynak": "2O", "sermaye": "2OA", "kv_borc": "2AA", "uv_borc": "2BA"}
# Banka (UFRS): satış yerine faaliyet gelirleri toplamı; borç/özkaynak bankada anlamsız → boş
BANKA_KOD = {"kar": "3Z", "satis": "3CE", "ozkaynak": "2O", "sermaye": "2OA"}


def kalemler(b: pd.DataFrame) -> pd.DataFrame:
    """(yil, ay) satırlı, kar/satis/ozkaynak/sermaye/borc sütunlu tablo."""
    kodlar = KOD if b["grup"].iloc[0] == "XI_29" else BANKA_KOD
    sec = {ad: b[b.kalem == k].drop_duplicates(["yil", "ay"]) for ad, k in kodlar.items()}
    t = pd.DataFrame({ad: s.set_index(["yil", "ay"])["deger"] for ad, s in sec.items() if len(s)})
    for c in ["kar", "satis", "ozkaynak", "sermaye", "kv_borc", "uv_borc"]:
        if c not in t:
            t[c] = np.nan
    t["borc"] = t[["kv_borc", "uv_borc"]].sum(axis=1, min_count=1)
    return t.sort_index()


def ttm(ytd: pd.Series) -> pd.Series:
    """Yıl başından birikimli seri → son 12 ay toplamı."""
    cik = {}
    for (y, a), v in ytd.items():
        if a == 12:
            cik[(y, a)] = v
        else:
            cik[(y, a)] = v + ytd.get((y - 1, 12), np.nan) - ytd.get((y - 1, a), np.nan)
    return pd.Series(cik).reindex(ytd.index)


def ceyreklik(ytd: pd.Series) -> pd.Series:
    return pd.Series({(y, a): v - (ytd.get((y, a - 3), np.nan) if a > 3 else 0.0) for (y, a), v in ytd.items()}).reindex(ytd.index)


def yayin_zamanlari(fr: pd.DataFrame, kod: str, donemler) -> pd.Series:
    """(yil, ay) → raporun ilk yayın zamanı; KAP'ta yoksa dönem sonu + GECIKME gün."""
    f = fr[fr.kod == kod].groupby(["yil", "donem"])["zaman"].min()
    cik = {}
    for y, a in donemler:
        z = f.get((y, a // 3))
        cik[(y, a)] = z if z is not None else pd.Timestamp(y, a, 1) + pd.offsets.MonthEnd(0) + pd.Timedelta(days=GECIKME)
    return pd.Series(cik)


def gune_ata(zaman: pd.Timestamp, takvim: pd.DatetimeIndex) -> pd.Timestamp | None:
    """Yayın zamanı → bu bilgiyi ilk kullanabilecek işlem günü (o günün 19:35 kesimine göre)."""
    i = takvim.searchsorted(zaman - KESIM)   # gün + 19:35 >= zaman olan ilk gün
    return takvim[i] if i < len(takvim) else None


def temel_ozellikler(kod: str, fiyat: pd.DataFrame, bilanco: pd.DataFrame, fr: pd.DataFrame,
                     tufe: pd.Series) -> pd.DataFrame:
    """Günlük (tarih indeksli) temel özellikler. tufe: aylık endeks (ay başı indeksli, yayın gecikmesi önemsiz:
    yalnız geçmiş dönemlerin reel karşılaştırması için kullanılır)."""
    takvim = fiyat.index
    k = kalemler(bilanco)
    k["kar_ttm"], k["satis_ttm"] = ttm(k["kar"]), ttm(k["satis"])
    k["kar_ceyrek"] = ceyreklik(k["kar"])
    t_d = pd.Series({(y, a): tufe.asof(pd.Timestamp(y, a, 1)) for y, a in k.index})
    onceki = k.shift(4)          # bir yıl önceki aynı çeyrek (tüm çeyrekler mevcutsa)
    t_o = t_d.shift(4)
    k["reel_kar_degisim"] = (k.kar_ttm / t_d - onceki.kar_ttm / t_o) / (onceki.ozkaynak.abs() / t_o)
    k["reel_satis_buyume"] = (k.satis_ttm / t_d) / (onceki.satis_ttm / t_o) - 1
    k["ceyrek_surpriz"] = (k.kar_ceyrek - onceki.kar_ceyrek * t_d / t_o) / k.ozkaynak.abs()
    k["roe"] = k.kar_ttm / k.ozkaynak.where(k.ozkaynak > 0)
    k["net_marj"] = k.kar_ttm / k.satis_ttm.where(k.satis_ttm > 0)
    k["borc_ozkaynak"] = k.borc / k.ozkaynak.where(k.ozkaynak > 0)
    yz = yayin_zamanlari(fr, kod, k.index)
    k["gun"] = [gune_ata(yz[i], takvim) for i in k.index]
    k["donem_sonu"] = [pd.Timestamp(y, a, 1) + pd.offsets.MonthEnd(0) for y, a in k.index]
    k = k.dropna(subset=["gun"])
    # Aynı gün birden fazla dönem açıklanırsa (geç kalan rapor) en yeni dönem geçerli
    son = k.reset_index(drop=True).sort_values(["gun", "donem_sonu"]).groupby("gun").last()
    son = son[son.donem_sonu == son.donem_sonu.cummax()]   # eski döneme geri dönülmez
    g = son.reindex(takvim, method="ffill")
    # Piyasa değeri: dönem sonundan sonraki bölünmeler hisse sayısını çarpar
    oran = fiyat["bolunme"].where(fiyat["bolunme"] > 0, 1.0)
    birikim = oran.cumprod()
    carpani = birikim / birikim.asof(g["donem_sonu"].fillna(takvim[0])).values
    pd_deger = fiyat["kapanis"] * g["sermaye"] * carpani
    cik = pd.DataFrame(index=takvim)
    cik["kazanc_getirisi"] = g.kar_ttm / pd_deger
    cik["defter_piyasa"] = g.ozkaynak / pd_deger
    cik["satis_piyasa"] = g.satis_ttm / pd_deger
    for c in ["roe", "net_marj", "borc_ozkaynak", "reel_kar_degisim", "reel_satis_buyume", "ceyrek_surpriz"]:
        cik[c] = g[c]
    gun_no = pd.Series(np.arange(len(takvim)), index=takvim)
    acik = pd.Series(gun_no.where(takvim.isin(son.index)), index=takvim).ffill()
    cik["rapor_gun"] = (gun_no - acik).clip(upper=120)
    cik["log_piyasa_degeri"] = np.log(pd_deger.where(pd_deger > 0))
    sinir = {"kazanc_getirisi": 1, "defter_piyasa": 5, "satis_piyasa": 10, "roe": 2, "net_marj": 2, "borc_ozkaynak": 20,
             "reel_kar_degisim": 2, "reel_satis_buyume": 5, "ceyrek_surpriz": 1}
    for c, s in sinir.items():
        cik[c] = cik[c].replace([np.inf, -np.inf], np.nan).clip(-s, s)
    return cik[OZELLIKLER]
