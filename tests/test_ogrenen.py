"""Öğrenen kopyalar: gelecek sızmıyor mu, ders yalnız ilgili alana mı gidiyor, kayıtlar değişmeden kalıyor mu."""

import json

import numpy as np
import pandas as pd
import pytest

from src.features.indicators import HEDEF_UFKU
from src.ileri_test import kayit, ogrenen as o

KODLAR = ["A", "B", "C"]
IX = pd.MultiIndex.from_tuples([(pd.Timestamp("2024-01-02"), k) for k in KODLAR], names=["tarih", "kod"])
HEDEF = pd.DataFrame({"hedef_yon": [0, 1, 1], "hedef_getiri": [-.02, .05, .05]}, index=IX)   # A piyasadan ayrı düştü


def _t(p, **k):
    return pd.DataFrame({"p": p, "teknik": 0., "mum": 0., "formasyon": 0., "haber": 0., "bilanco": 0., **k}, index=IX)


def test_bilanco_hatasi_yalniz_v4e_gider():
    bilen = dict(p=[.4, .6, .6], teknik=[-1., 1, 1])
    w = o.dersler({"v1": _t(**bilen), "v2": _t(**bilen), "v3": _t(**bilen), "v4": _t([.7, .6, .6], teknik=[-1., 1, 1], bilanco=[2., 0, 0])}, HEDEF).loc[IX[0]]
    assert w["v1"] == w["v2"] == w["v3"] == 1.375 and w["v4"] == 1.625


def test_her_alan_yalniz_onu_goren_modellere():
    f = lambda a: _t([.7, .6, .6], **{a: [1., 1, 1]})
    w = o.dersler({"v1": f("teknik"), "v2": f("mum"), "v3": f("haber"), "v4": f("bilanco")}, HEDEF)
    assert list(w.loc[IX[0]]) == [1.25, 1.5, 1.75, 2.0]
    assert (w.loc[IX[1:]] == 1).all().all()        # piyasayla aynı yön: ders yok


def test_donem_baslari():
    g = pd.bdate_range("2026-12-01", "2027-01-15").drop(pd.Timestamp("2027-01-01"))
    b = lambda gun, s, geri=0: str(o.donem_basi(g, pd.Timestamp(gun), s, geri).date())
    assert b("2026-12-30", "gunluk") == "2026-12-30" and b("2026-12-30", "gunluk", 1) == "2026-12-29"
    assert b("2026-12-30", "haftalik") == "2026-12-28" and b("2027-01-04", "haftalik") == "2027-01-04"
    assert b("2027-01-05", "aylik") == "2027-01-04" and b("2027-01-05", "aylik", 1) == "2026-12-01"
    assert len({b(x, "iki_haftalik") for x in g[g >= "2026-12-07"]}) == 3


@pytest.fixture
def ortam(tmp_path, monkeypatch):
    """3 hisse, 130 iş günü; küçük modellerle bütün akış."""
    monkeypatch.setattr(o, "EN_AZ_OZEL", 60)
    monkeypatch.setitem(o.train.LGBM_AYARLARI, "n_estimators", 20)
    monkeypatch.setitem(o.train.LGBM_AYARLARI, "learning_rate", 0.1)
    monkeypatch.setitem(o.train.LGBM_AYARLARI, "min_child_samples", 5)
    u, g = np.random.default_rng(0), pd.bdate_range("2026-06-01", periods=130)
    ix = pd.MultiIndex.from_product([g, KODLAR], names=["tarih", "kod"])
    t = pd.DataFrame(u.normal(size=(len(ix), len(o.OZ["v4"]))).astype("float32"), index=ix, columns=o.OZ["v4"])
    t["hedef_getiri"] = t["getiri_1"] * .02 + u.normal(0, .02, len(t))
    t["hedef_yon"] = (t["hedef_getiri"] > 0).astype(float)
    son = {d: g[i + 1 + HEDEF_UFKU] if i + 1 + HEDEF_UFKU < len(g) else pd.NaT for i, d in enumerate(g)}
    t["hedef_bitis_yon"] = [son[d] for d in ix.get_level_values(0)]
    for s in o.SIKLIKLAR:
        for m in o.OZ:
            t[f"w_{s}_{m}"] = np.float32(1)
    return t, g, tmp_path / "it"


def _isle(t, g, kok, gun, tab=None, **k):
    b = t.xs(gun, level="tarih", drop_level=False)[o.OZ["v4"]]
    return o.gun_isle(gun, t if tab is None else tab, b, g, pd.Series(100., index=KODLAR), kok, pd.Timestamp(f"{gun:%Y-%m-%d} 19:40", tz="Europe/Istanbul"), 1, **k)


def test_butun_akis_ve_tekrar(ortam):
    t, g, kok = ortam
    assert _isle(t, g, kok, g[-2]) == []
    for s in o.SIKLIKLAR:
        for m in o.OZ:
            assert kayit.dogrula(kok / s / m, turler=("tahmin",)) == [] and len(kayit.zinciri_oku(kok / s / m)) == 1
            b = json.loads((kok / s / m / "model_surumu.json").read_text(encoding="utf-8"))
            assert pd.Timestamp(b["egitim_son_tarih"]) < pd.Timestamp(b["donem_basi"]) - pd.offsets.BDay(HEDEF_UFKU)
    onceki = {p: p.read_bytes() for p in kok.rglob("*") if p.is_file()}
    assert _isle(t, g, kok, g[-2]) == [] and onceki == {p: p.read_bytes() for p in kok.rglob("*") if p.is_file()}   # ikinci çalışma değiştirmez
    assert _isle(t, g, kok, g[-1]) == []
    e = pd.read_csv(kok / "aylik" / "v4" / "egitimler.csv")
    assert len(e) == 1 and len(pd.read_csv(kok / "gunluk" / "v4" / "egitimler.csv")) == 2     # aylık aynı model, günlük yeni model


def test_gelecek_sizmaz(ortam):
    """Dönem başından sonra belli olan sonuçlar değişse de tahmin aynı kalır."""
    t, g, kok = ortam
    x = t.copy()
    gec = ~(x["hedef_bitis_yon"] < g[-1])
    x.loc[gec, "hedef_yon"] = 1 - x.loc[gec, "hedef_yon"]
    _isle(t, g, kok, g[-1]); _isle(t, g, kok.parent / "it2", g[-1], x)
    for s in o.SIKLIKLAR:
        a, b = (k / s / "v4" / "tahminler" / f"{g[-1]:%Y-%m-%d}.csv" for k in (kok, kok.parent / "it2"))
        assert a.read_bytes() == b.read_bytes()


def test_bozuk_model_yerine_onceki_donem(ortam, monkeypatch):
    t, g, kok = ortam
    asil = o._is
    def bozuk(kol, s, m, bas, te):
        r = asil(kol, s, m, bas, te)
        if (kol, s, m) == ("kopya", "gunluk", "v2") and bas == g[-1]:
            r[7]["p"] = 0.5
        return r
    monkeypatch.setattr(o, "_is", bozuk)
    sorun = _isle(t, g, kok, g[-1])
    assert len(sorun) == 1 and "gunluk/v2" in sorun[0]
    assert kayit.zinciri_oku(kok / "gunluk" / "v2")["model_surumu"].iloc[0].endswith(f"{g[-2]:%Y-%m-%d}")


def test_yazilan_satir_degismez_ve_dersler_eklenir(ortam):
    t, g, kok = ortam
    tarih = t.index.get_level_values("tarih")
    taban = t[tarih < g[100]]
    c = t[[*o.OZ["v4"], *o.HEDEF]].copy(); c.loc[c["hedef_bitis_yon"].isna(), "hedef_yon"] = np.nan
    ilk = o.yeni_satirlar(c[tarih < g[110]], taban, None)
    c2 = c.copy(); c2["getiri_5"] = 9.0
    son = o.yeni_satirlar(c2, taban, ilk)
    assert (son.loc[ilk.index, "getiri_5"] != 9).all() and (son.loc[~son.index.isin(ilk.index), "getiri_5"] == 9).all()
    assert son["hedef_yon"].notna().all() and not son.index.isin(taban.index).any()
    _isle(t, g, kok, g[105])
    e = o.egitim_tablosu(taban, son, kok)
    assert len(e) == len(taban) + len(son) and list(e.columns) == list(taban.columns)
    w = e.loc[[g[105]], [f"w_haftalik_{m}" for m in o.OZ]]
    assert w.to_numpy().max() > 1 and w.to_numpy().max() <= 2 and (e.loc[[g[104]], w.columns] == 1).all().all()


def test_sorun():
    f = lambda p: pd.DataFrame({"yukselis_olasiligi": p})
    iyi = np.linspace(.4, .6, 100)
    assert o.sorun(f(iyi), 100, 10, 1) == ""
    assert all(o.sorun(*x) for x in ((f(iyi), 99, 10, 1), (f(iyi), 100, 0, 1), (f([.5] * 100), 100, 10, 1), (f([*iyi[:99], np.nan]), 100, 10, 1), (f(iyi + .35), 100, 10, 1)))
