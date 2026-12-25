"""Durum maili: ne zaman gider, eksik kaydı ve bozuk dosyayı bildirir mi, yeni modeli kendisi bulur mu."""

import numpy as np
import pandas as pd
import pytest

from src.ileri_test import kayit, posta

GUN = pd.Timestamp("2026-12-25")   # cuma


def _z(s):
    return pd.Timestamp(s, tz="Europe/Istanbul")


def _tahmin():
    p = np.linspace(0.4, 0.65, 100)
    return pd.DataFrame({"kod": [f"H{i}" for i in range(100)], "yukselis_olasiligi": p, "sinyal": np.where(p > 0.6, "güçlü al", "al değil")})


@pytest.fixture
def kok(tmp_path):
    for d in (tmp_path, tmp_path / "v2", tmp_path / "haftalik" / "v1"):
        kayit.tahmin_kaydet(_tahmin(), GUN, "x", simdi=_z("2026-12-25 19:40"), dizin=d)
    kayit.tahmin_kaydet(_tahmin(), GUN, "-", simdi=_z("2026-12-25 10:20"), dizin=tmp_path, tur="acilis")
    return tmp_path


@pytest.fixture
def veri():
    g = pd.bdate_range("2026-12-01", "2026-12-25")
    return {f"H{i}.IS": pd.DataFrame({"duz_acilis": 10.0, "duz_kapanis": 10.0}, index=g) for i in range(100)}


def test_modeller_klasorden_bulunur(kok):
    assert list(posta.modelleri_bul(kok)) == ["v1", "v2", "haftalik/v1"]


def test_rapor_gunu():
    assert posta.rapor_gunu(_z("2026-12-25 19:40")) == GUN
    assert posta.rapor_gunu(_z("2026-12-26 03:00")) == GUN     # cumartesi gecesi: cuma
    assert posta.rapor_gunu(_z("2026-12-28 08:00")) == GUN     # pazartesi sabahı: cuma
    assert posta.rapor_gunu(_z("2026-12-27 20:00")) == GUN     # pazar akşamı: cuma


def test_gunde_bir_kez_ve_eksikte_gec_saatte(kok):
    assert posta.sirasi_mi(GUN, _z("2026-12-25 19:41"), kok)
    posta._damgala(GUN, kok)
    assert not posta.sirasi_mi(GUN, _z("2026-12-25 23:00"), kok)
    ertesi = pd.Timestamp("2026-12-28")
    assert not posta.sirasi_mi(ertesi, _z("2026-12-28 19:41"), kok)
    assert posta.sirasi_mi(ertesi, _z("2026-12-28 22:05"), kok) and posta.sirasi_mi(ertesi, _z("2026-12-29 03:00"), kok)


def test_sorunsuz_gun(kok, veri):
    modeller, sorunlar = posta.durum_topla(GUN, veri, kok)
    konu, metin, govde = posta.icerik(GUN, modeller, sorunlar)
    assert sorunlar == [] and "sorun yok" in konu and "haftalik/v1" in metin and "haftalik/v1" in govde


def test_eksik_ve_bozuk_kayit_bildirilir(kok, veri):
    ertesi = pd.Timestamp("2026-12-28")
    kayit.tahmin_kaydet(_tahmin(), ertesi, "x", simdi=_z("2026-12-28 19:40"), dizin=kok)
    f = kok / "v2" / "tahminler" / "2026-12-25.csv"
    f.write_text(f.read_text(encoding="utf-8").replace("0.4", "0.5", 1), encoding="utf-8")
    _, sorunlar = posta.durum_topla(ertesi, veri, kok)
    m = "\n".join(sorunlar)
    assert "v2: 28.12 tahmini YOK" in m and "DEĞİŞTİRİLMİŞ" in m and "açılış" in m and "v1: 28.12" not in m.replace("haftalik/v1: 28.12", "")


def test_hic_kayit_yoksa_tek_satir(kok, veri):
    _, sorunlar = posta.durum_topla(pd.Timestamp("2026-12-28"), veri, kok)
    assert len(sorunlar) == 1 and "tatil" in sorunlar[0]


def test_zayif_siralama_uyarisi(kok, veri):
    """Model hep ters sıralıyorsa ve 10 gün dolduysa uyarır."""
    d = kok / "v9"
    for g in pd.bdate_range("2026-12-01", periods=11):
        kayit.tahmin_kaydet(_tahmin(), g, "x", simdi=_z(f"{g.date()} 19:40"), dizin=d)
    for i in range(100):
        veri[f"H{i}.IS"]["duz_acilis"] = np.linspace(10, 12 if i < 50 else 8, 19)
    assert any("sıralama gücü zayıf" in x for x in posta.model_durumu(d, GUN, veri)["sorun"])


def test_gonderim_kendine_gider():
    olan = {}

    class Smtp:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def login(self, a, s): olan["giris"] = (a, s)
        def send_message(self, m): olan["m"] = m
    posta.gonder("konu", "metin", "<p>x</p>", "a@example.com", "ab cd", Smtp)
    assert olan["giris"] == ("a@example.com", "abcd") and olan["m"]["To"] == olan["m"]["From"] == "a@example.com"
