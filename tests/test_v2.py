"""v2 (mumlu model): özellikler, dondurma, v1'den bağımsız kayıt, karşılaştırma tablosu."""

import numpy as np
import pandas as pd
import pytest

from src.features.mum import MUM_OZELLIKLERI, mum_ozellikleri
from src.ileri_test import kayit, v2
from src.ileri_test.model import ModelDegisti
from src.models import train

TZ = "Europe/Istanbul"


def fiyat(n=400, tohum=0, bas="2022-01-03"):
    rng = np.random.default_rng(tohum)
    k = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, n)))
    a = np.r_[k[0], k[:-1]] * (1 + rng.normal(0, 0.004, n))
    y, d = np.maximum(a, k) * (1 + rng.uniform(0, 0.01, n)), np.minimum(a, k) * (1 - rng.uniform(0, 0.01, n))
    t = pd.DataFrame({"acilis": a, "yuksek": y, "dusuk": d, "kapanis": k, "hacim": 1e6}, index=pd.bdate_range(bas, periods=n, name="tarih"))
    return t.assign(**{f"duz_{s}": t[s] for s in ["acilis", "yuksek", "dusuk", "kapanis"]}, temettu=0.0, bolunme=0.0)


def test_mumlar_gelecege_bakmaz_ve_fiyat_olceginden_bagimsiz():
    d = fiyat()
    tam = mum_ozellikleri(d)
    assert list(tam.columns) == MUM_OZELLIKLERI
    pd.testing.assert_frame_equal(tam.iloc[:250], mum_ozellikleri(d.iloc[:250]))
    pd.testing.assert_frame_equal(tam, mum_ozellikleri(d * 7.0))


def test_bilinen_kaliplar():
    d = fiyat(60)
    s = [f"duz_{x}" for x in ["acilis", "yuksek", "dusuk", "kapanis"]]
    duz = np.linspace(120, 100, 60)                       # düşüş trendi
    d[s] = np.column_stack([duz + .1, duz + .6, duz - .6, duz - .1])
    d.iloc[-2, d.columns.get_indexer(s)] = [100.5, 100.6, 99.4, 99.5]
    d.iloc[-1, d.columns.get_indexer(s)] = [99.3, 101.6, 99.2, 101.5]    # önceki düşen gövdeyi yutan yükseliş
    assert mum_ozellikleri(d)["yutan"].iloc[-1] == 1
    d.iloc[-1, d.columns.get_indexer(s)] = [99.3, 99.5, 97.0, 99.45]     # uzun alt gölge: çekiç
    assert mum_ozellikleri(d)["cekic_asili"].iloc[-1] == 1


@pytest.fixture(scope="module")
def donmus(tmp_path_factory):
    veri = {f"H{i}.IS": fiyat(tohum=i) for i in range(4)}
    endeks, dizin = fiyat(tohum=9), tmp_path_factory.mktemp("v2")
    onceki = list(train.OZELLIKLER)
    v2.dondur(v2.tablo_olustur(veri, endeks, None, None), "2023-05-01", dizin)
    assert train.OZELLIKLER == onceki          # v1'in özellik listesi bozulmaz
    return veri, endeks, dizin


def test_gunluk_kayit_bir_kez_ve_suresinde(donmus):
    veri, endeks, dizin = donmus
    t = endeks.index[-1]
    gec = kayit.son_gecerli_zaman(t) + pd.Timedelta(minutes=1)
    assert v2.gunluk_kaydet(veri, endeks, None, t, dizin, gec) is None          # süre doldu: geriye dönük kayıt yok
    aksam = pd.Timestamp(f"{t.date()} 19:40", tz=TZ)
    yol = v2.gunluk_kaydet(veri, endeks, None, t, dizin, aksam)
    assert len(pd.read_csv(yol)) == 4 and v2.dogrula(dizin) == []
    assert v2.gunluk_kaydet(veri, endeks, None, t, dizin, aksam) is None        # aynı gün ikinci kez yazılmaz
    with pytest.raises(FileExistsError):
        v2.dondur(pd.DataFrame(), "2023-05-01", dizin)


def test_model_degisirse_tahmin_yok(donmus, tmp_path):
    import shutil
    d = tmp_path / "v2"
    shutil.copytree(donmus[2], d)
    with open(d / "model" / "model_v2.joblib", "ab") as f:
        f.write(b"x")
    with pytest.raises(ModelDegisti):
        v2.yukle(d)


def test_karsilastirma_yalniz_ortak_gunler():
    veri = {f"H{i}.IS": fiyat(tohum=i) for i in range(6)}
    g = veri["H0.IS"].index
    def t(gunler, tohum):
        rng = np.random.default_rng(tohum)
        return pd.concat([pd.DataFrame({"kod": [f"H{i}" for i in range(6)], "yukselis_olasiligi": rng.random(6), "sinyal": "güçlü al",
                                        "kapanis": 1.0, "tahmin_tarihi": x}) for x in gunler], ignore_index=True)
    k = v2.karsilastir(t([g[100], g[101], g[-2]], 1), t([g[101], g[-2]], 2), veri)
    assert k["tahmin_gunu"].tolist() == ["TOPLAM", f"{g[-2]:%Y-%m-%d}", f"{g[101]:%Y-%m-%d}"]
    assert k["durum"].tolist() == ["1 gün tamamlandı", "bekliyor", "tamamlandı"]
    assert np.isnan(k.loc[1, "v1_isabet"]) and k.loc[0, "hisse"] == 6
    assert v2.karsilastir(t([g[100]], 1), pd.DataFrame(), veri).empty
