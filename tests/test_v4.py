"""v4: yeni çeyrek raporlarının bulunması ve eklenmesi, temel özelliklerin geleceğe bakmaması."""

import httpx
import pandas as pd
import pytest

from src.features import temel
from src.ileri_test import v4


def _kalemler(kod="H0", son=(2026, 9)):
    donemler = [(y, a) for y in (2025, 2026) for a in (3, 6, 9, 12) if (y, a) <= son]
    return pd.DataFrame([{"kod": kod, "yil": y, "ay": a, "kalem": k, "deger": d, "grup": "XI_29"}
                         for y, a in donemler for k, d in (("3Z", 10.0 * a), ("3C", 100.0 * a), ("2O", 500.0), ("2OA", 50.0))])


def _haber(kod, zaman, baslik="Finansal Rapor"):
    return {"kod": kod, "zaman": pd.Timestamp(zaman), "baslik": baslik}


@pytest.fixture
def temel_dizini(tmp_path):
    _kalemler().to_csv(tmp_path / "kalemler.csv", index=False)
    pd.DataFrame([{"kod": "H0", "yil": 2026, "donem": 3, "zaman": pd.Timestamp("2026-11-05 18:00")}]).to_csv(tmp_path / "yayinlar.csv", index=False)
    return tmp_path


def test_yeni_rapor_yalniz_donem_bittikten_sonraki_ilk_bildirim():
    h = pd.DataFrame([_haber("H0", "2026-11-20 10:00"),                       # 9. ay raporunun düzeltmesi: yeni dönem değil
                      _haber("H0", "2027-02-20 18:30", "Finansal Tablo ve-veya Dipnot Değişikliği"),
                      _haber("H0", "2027-03-02 18:45"), _haber("H0", "2027-03-05 18:45"),
                      _haber("H9", "2027-03-01 18:00")])                        # bilançosu hiç olmayan hisse
    k = _kalemler()
    assert v4.yeni_raporlar(h, k, None) == [("H0", 2026, 12, pd.Timestamp("2027-03-02 18:45"))]
    assert v4.yeni_raporlar(h.iloc[:2], k, None) == [] and v4.yeni_raporlar(None, k, None) == []


class _Yanit:
    def __init__(self, deger, durum=200):
        self.deger, self.status_code = deger, durum

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("hata", request=httpx.Request("GET", "http://x"), response=httpx.Response(self.status_code))

    def json(self):
        return {"value": self.deger}


def test_temel_guncelle_yeni_ceyregi_ekler(temel_dizini):
    istekler = []
    def istemci(url, params, **_):
        istekler.append(params)
        return _Yanit([{"itemCode": "3Z", "value4": "123"}, {"itemCode": "2O", "value4": 900}, {"itemCode": "1A", "value4": 5},
                       {"itemCode": "3C", "value4": ""}])
    h = pd.DataFrame([_haber("H0", "2027-03-02 18:45")])
    assert v4.temel_guncelle(temel_dizini, h, istemci, uyu=lambda s: None) == 1
    assert istekler[0]["year4"] == 2026 and istekler[0]["period4"] == 12 and istekler[0]["financialGroup"] == "XI_29"
    k, y = v4.temel_oku(temel_dizini)
    yeni = k[(k.yil == 2026) & (k.ay == 12)]
    assert sorted(yeni.kalem) == ["2O", "3Z"] and yeni.set_index("kalem").loc["3Z", "deger"] == 123
    assert y.iloc[-1].tolist() == ["H0", 2026, 4, pd.Timestamp("2027-03-02 18:45")]
    assert v4.temel_guncelle(temel_dizini, h, istemci, uyu=lambda s: None) == 0 and len(istekler) == 1   # bir kez eklenir


def test_temel_guncelle_veri_yoksa_ya_da_hata_varsa_dokunmaz(temel_dizini):
    once = (temel_dizini / "kalemler.csv").read_bytes()
    h = pd.DataFrame([_haber("H0", "2027-03-02 18:45")])
    assert v4.temel_guncelle(temel_dizini, h, lambda *a, **k: _Yanit([]), uyu=lambda s: None) == 0
    assert v4.temel_guncelle(temel_dizini, h, lambda *a, **k: _Yanit([], 503), uyu=lambda s: None) == 0
    assert (temel_dizini / "kalemler.csv").read_bytes() == once


def test_temel_ozellik_rapor_yayinlanmadan_degismez(temel_dizini):
    tk = pd.bdate_range("2026-10-01", "2027-03-31")
    fiyat = pd.DataFrame({"kapanis": 10.0, "bolunme": 0.0}, index=tk)
    tufe = pd.Series(100.0, index=pd.date_range("2024-01-01", "2027-03-01", freq="MS"))
    k, y = v4.temel_oku(temel_dizini)
    once = temel.temel_ozellikler("H0", fiyat, k.drop(columns="kod"), y, tufe)
    k2 = pd.concat([k, _kalemler(son=(2026, 12)).query("yil == 2026 and ay == 12")])
    y2 = pd.concat([y, pd.DataFrame([{"kod": "H0", "yil": 2026, "donem": 4, "zaman": pd.Timestamp("2027-03-02 19:40")}])])
    sonra = temel.temel_ozellikler("H0", fiyat, k2.drop(columns="kod"), y2, tufe)
    # 19:35'ten sonra gelen rapor ertesi işlem gününe sayılır
    pd.testing.assert_frame_equal(once.loc[:"2027-03-02"], sonra.loc[:"2027-03-02"])
    assert sonra.loc["2027-03-03", "rapor_gun"] == 0 and not once.loc["2027-03-03"].equals(sonra.loc["2027-03-03"])


def test_v4_ozellikleri_v3_ustune_temel():
    assert v4.OZELLIKLER[:len(v4.v3.OZELLIKLER)] == v4.v3.OZELLIKLER and v4.OZELLIKLER[len(v4.v3.OZELLIKLER):] == temel.OZELLIKLER
