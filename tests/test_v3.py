"""v3: formasyon ve haber özellikleri, haber bekleme kuralı, üç modelli karşılaştırma."""

import numpy as np
import pandas as pd
import pytest

from src.data import cache, kap
from src.features.formasyon import FORMASYON_OZELLIKLERI, formasyon_ozellikleri
from src.features.haber import HABER_OZELLIKLERI, haber_ozellikleri, islem_gunune_ata
from src.ileri_test import karsilastirma, kayit, v3
from tests.test_v2 import fiyat

TZ = "Europe/Istanbul"
TK = pd.bdate_range("2025-01-01", periods=300)


def sahte_haberler(n=400, tohum=0):
    rng = np.random.default_rng(tohum)
    return pd.DataFrame({"kap_no": range(n), "kod": rng.choice(["H0", "H1"], n), "etiket": rng.choice(["olumlu", "olumsuz", "nötr"], n),
                         "zaman": TK[rng.integers(0, 300, n)] + pd.to_timedelta(rng.integers(0, 86400, n), unit="s")})


def test_formasyon_gelecege_bakmaz():
    d = fiyat(500, 3)
    tam = formasyon_ozellikleri(d)
    assert list(tam.columns) == FORMASYON_OZELLIKLERI and (tam[["ikili", "ucgen"]] != 0).any().all()
    for kes in (200, 333, 498):
        pd.testing.assert_frame_equal(tam.iloc[:kes], formasyon_ozellikleri(d.iloc[:kes]))


def test_haber_kesim_saati():
    tk = pd.DatetimeIndex(["2026-12-10", "2026-12-11", "2026-12-14"])
    z = ["2026-12-10 19:35:00", "2026-12-10 19:35:01", "2026-12-11 20:00:00", "2026-12-12 11:00:00", "2026-12-14 19:36:00"]
    assert [None if pd.isna(x) else f"{x:%d}" for x in islem_gunune_ata(z, tk)] == ["10", "11", "14", "14", None]


def test_haber_gelecege_bakmaz_ve_kisa_gecmis_ayni_sonucu_verir():
    h = sahte_haberler()
    tam = haber_ozellikleri(h, TK, ["H0", "H1"], "2025-01-01")
    assert list(tam.columns) == HABER_OZELLIKLERI
    kesim = TK[200] + pd.Timedelta(hours=19, minutes=35)
    once = haber_ozellikleri(h[h["zaman"] <= kesim], TK[:201], ["H0", "H1"], "2025-01-01")
    pd.testing.assert_frame_equal(tam.loc[:TK[200]], once, check_freq=False)
    # Canlıda yalnız son aylar yüklenir: son günün değeri tam arşivle aynı olmalı
    kisa = haber_ozellikleri(h, TK, ["H0", "H1"], TK[200])
    pd.testing.assert_frame_equal(tam.loc[[TK[-1]]], kisa.loc[[TK[-1]]], check_freq=False)


@pytest.fixture
def kap_dizini(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "VERI_DIZINI", tmp_path)
    def yaz(kontrol, durum="etiketlendi", zaman="2026-12-14 19:00"):
        cache.yaz(pd.DataFrame([{**dict.fromkeys(kap.SUTUNLAR, ""), "kap_no": 1, "kod": "H0", "zaman": pd.Timestamp(zaman), "durum": durum}]), kap.DOSYA, kap.KLASOR)
        cache.yaz(pd.DataFrame({"zaman": [pd.Timestamp(kontrol)]}), "kontrol", kap.KLASOR)
    return yaz


def test_haberler_eksikse_v3_bekler(kap_dizini):
    gun, aksam, sabah = pd.Timestamp("2026-12-14"), pd.Timestamp("2026-12-14 19:40", tz=TZ), pd.Timestamp("2026-12-15 08:05", tz=TZ)
    assert "alınmadı" in v3.haber_hazir_mi(gun, aksam)                   # hiç toplanmamış
    kap_dizini("2026-12-14 18:45")
    assert "alınmadı" in v3.haber_hazir_mi(gun, aksam)                   # 19:35'ten önceki liste yetmez
    kap_dizini("2026-12-14 19:37", "bekliyor")
    assert "bekleniyor" in v3.haber_hazir_mi(gun, aksam) and v3.haber_hazir_mi(gun, sabah) == ""
    kap_dizini("2026-12-14 19:37", "bekliyor", "2026-12-14 19:36")       # kesimden sonraki haber bugünü bekletmez
    assert v3.haber_hazir_mi(gun, aksam) == ""


def test_v3_gunluk_kayit(tmp_path, kap_dizini):
    veri, endeks, dizin = {f"H{i}.IS": fiyat(tohum=i) for i in range(4)}, fiyat(tohum=9), tmp_path / "v3"
    dizin.mkdir()
    g = endeks.index
    h = pd.DataFrame({"kap_no": range(100), "kod": "H0", "zaman": g[-100:] + pd.Timedelta(hours=12), "etiket": ["olumlu", "olumsuz"] * 50})
    h.to_csv(dizin / v3.GECMIS.name, index=False)
    with pytest.MonkeyPatch.context() as m:
        m.setattr(v3, "GECMIS_BASI", str(g[-100].date()))
        v3.v2.dondur(v3.tablo_olustur(veri, endeks, None, None, h, g[0]), "2023-05-01", dizin, "v3", v3.OZELLIKLER)
        t = g[-1]
        aksam = pd.Timestamp(f"{t.date()} 19:40", tz=TZ)
        assert v3.gunluk_kaydet(veri, endeks, None, t, dizin, aksam) is None
        kap_dizini(f"{t.date()} 19:37", zaman=f"{t.date()} 10:00")
        c = pd.read_csv(v3.gunluk_kaydet(veri, endeks, None, t, dizin, aksam))
    assert len(c) == 4 and c.set_index("kod").loc["H0", "haber_sayisi_5"] >= 5 and v3.dogrula(dizin) == []


def test_karsilastirma_toplam_yalniz_ortak_gunler():
    veri = {f"H{i}.IS": fiyat(tohum=i) for i in range(6)}
    g = veri["H0.IS"].index
    def t(gunler, tohum):
        rng = np.random.default_rng(tohum)
        return pd.concat([pd.DataFrame({"kod": [f"H{i}" for i in range(6)], "yukselis_olasiligi": rng.random(6), "sinyal": "güçlü al",
                                        "kapanis": 1.0, "tahmin_tarihi": x}) for x in gunler], ignore_index=True)
    m = {"v1": t([g[99], g[100], g[101], g[-2]], 1), "v2": t([g[100], g[101], g[-2]], 2), "v3": t([g[101], g[-2]], 3)}
    k = karsilastirma.tablo(m, veri)
    assert k["tahmin_gunu"].tolist() == ["TOPLAM", *(f"{x:%Y-%m-%d}" for x in (g[-2], g[101], g[100]))]
    assert k["durum"].tolist() == ["1 gün tamamlandı", "bekliyor", "tamamlandı", "tamamlandı"]
    assert k.loc[0, "v3_isabet"] == k.loc[2, "v3_isabet"] and np.isnan(k.loc[1, "v1_isabet"]) and np.isnan(k.loc[3, "v3_isabet"])
    assert karsilastirma.tablo({"v1": m["v1"], "v2": pd.DataFrame()}, veri).empty
