"""EVDS günlük yenileme: günde bir kez, bozuk veri eskisinin yerine geçmez."""

import pandas as pd
import pytest

from src.data import cache, fetch, makro

SIMDI = pd.Timestamp("2026-12-29 19:30", tz="Europe/Istanbul")


def _tablo(ay, carpan=1.0):
    g = pd.date_range("2026-01-01", periods=ay, freq="MS")
    return pd.DataFrame({"tufe": [100.0 * carpan + i for i in range(ay)], "tufe_yayin_tarihi": g + pd.DateOffset(months=1, days=2), "politika_faizi": 36.0}, index=g)


@pytest.fixture
def ortam(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "VERI_DIZINI", tmp_path)
    cache.yaz(_tablo(10), "evds", "makro")
    d = {"gelen": _tablo(11), "sayi": 0}

    def sahte(yenile):
        assert yenile
        d["sayi"] += 1
        if d["gelen"] is None:
            return cache.oku("evds", "makro")
        import os
        yol = cache.yaz(d["gelen"], "evds", "makro")
        os.utime(yol, (2e9 + d["sayi"], 2e9 + d["sayi"]))   # her yazım ayrı zaman
        return d["gelen"]
    monkeypatch.setattr(fetch, "evds_verisi", sahte)
    return d


def test_gunde_bir_kez(ortam):
    # dosya az önce yazılmış görünse de işaret yoksa yenilenir
    assert makro.yenile(SIMDI) and makro.yenile(SIMDI) and ortam["sayi"] == 1
    assert len(cache.oku("evds", "makro")) == 11
    assert makro.yenile(SIMDI + pd.Timedelta(days=1)) and ortam["sayi"] == 2


@pytest.mark.parametrize("gelen", [None, _tablo(9), _tablo(11, 2.0), _tablo(11).assign(politika_faizi=float("nan"))])
def test_hatali_veri_eskiyi_bozmaz_ve_yeniden_denenir(ortam, gelen):
    ortam["gelen"] = gelen
    assert not makro.yenile(SIMDI)
    pd.testing.assert_frame_equal(cache.oku("evds", "makro"), _tablo(10), check_freq=False)
    assert not makro.yenile(SIMDI) and ortam["sayi"] == 2
