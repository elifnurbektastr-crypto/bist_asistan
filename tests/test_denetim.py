"""Süre denetimi: süresi dolan eksik gün işi kırmızı yapar; tatil, bekleyen gün ve bildirilen eksik yapmaz."""

import re

import pandas as pd
import pytest

from src import config
from src.ileri_test import denetim, gunluk, kayit, posta
from src.ileri_test import model as it_model
from tests.test_posta import _tahmin, _z

ONCEKI, GUN = "2027-01-04", "2027-01-05"   # pazartesi, salı
GUNLER = pd.DatetimeIndex([ONCEKI, GUN])


def _yaz(kok, gun, adlar=("", "v2"), acilis=True):
    for ad in adlar:
        kayit.tahmin_kaydet(_tahmin(), gun, "x", simdi=_z(f"{gun} 19:40"), dizin=kok / ad)
    if acilis:
        kayit.tahmin_kaydet(_tahmin(), gun, "-", simdi=_z(f"{gun} 10:20"), dizin=kok, tur="acilis")


@pytest.fixture
def kok(tmp_path):
    _yaz(tmp_path, ONCEKI)
    return tmp_path


def test_sure_dolmadan_sorun_yok_dolunca_var(kok):
    _yaz(kok, GUN, adlar=("v2",))
    assert denetim.eksikler(_z("2027-01-06 09:54"), GUNLER, kok)[0] == []
    sorunlar, damga = denetim.eksikler(_z("2027-01-06 10:01"), GUNLER, kok)
    assert sorunlar == [f"{GUN}: tahmin yok, süresi doldu (v1)"] and damga == {"tahmin": GUN}


def test_her_sey_kayitliysa_yesil(kok):
    _yaz(kok, GUN)
    assert denetim.eksikler(_z("2027-01-06 10:01"), GUNLER, kok)[0] == []


def test_ayni_eksik_bir_kez_bildirilir(kok):
    _yaz(kok, GUN, adlar=("v2",))
    simdi = _z("2027-01-06 10:01")
    denetim._damgala(denetim.eksikler(simdi, GUNLER, kok)[1], kok)
    assert denetim.eksikler(simdi, GUNLER, kok)[0] == []


def test_acilis_eksigi_seans_bitince_bildirilir(kok):
    _yaz(kok, GUN, acilis=False)
    assert denetim.eksikler(_z("2027-01-05 17:59"), GUNLER, kok)[0] == []
    assert denetim.eksikler(_z("2027-01-05 18:20"), GUNLER, kok)[0] == [f"{GUN}: açılış fiyatları kaydedilmedi, süresi doldu"]


def test_hic_kayit_yoksa_endeks_karar_verir(kok):
    simdi, sonraki = _z("2027-01-07 10:01"), pd.Timestamp("2027-01-06")
    _yaz(kok, "2027-01-06")
    assert denetim.eksikler(simdi, GUNLER[:1], kok)[0] == []                          # veri gelmedi: karar sonraya
    assert denetim.eksikler(simdi, GUNLER[:1].append(pd.DatetimeIndex([sonraki])), kok)[0] == []   # tatil
    assert len(denetim.eksikler(simdi, GUNLER.append(pd.DatetimeIndex([sonraki])), kok)[0]) == 2   # işlem günüymüş


def test_uzun_suren_veri_kesintisi_sessiz_kalmaz(kok):
    assert denetim.eksikler(_z("2027-01-12 10:01"), GUNLER[:1], kok)[0] == []
    sorunlar, damga = denetim.eksikler(_z("2027-01-14 10:01"), GUNLER[:1], kok)
    assert len(sorunlar) == 1 and "ne kayıt ne fiyat verisi" in sorunlar[0] and damga["belirsiz"] == "2027-01-13"


def test_durum_maili_gitmediyse_bildirilir(kok):
    _yaz(kok, GUN)
    (kok / posta.DAMGA).write_text(f"{ONCEKI}\n", encoding="utf-8")
    assert denetim.eksikler(_z("2027-01-06 10:01"), GUNLER, kok)[0] == [f"{GUN}: durum maili gönderilemedi"]


def test_sahte_tatil_satiri_islem_gunu_sayilmaz():
    e = pd.DataFrame({"hacim": [5, 0]}, index=GUNLER)
    assert list(denetim.islem_gunleri(e)) == [pd.Timestamp(ONCEKI)]


def test_degisen_model_ayri_kodla_cikar(monkeypatch):
    def bozuk():
        raise it_model.ModelDegisti("x")
    monkeypatch.setattr(gunluk, "gunluk", bozuk)
    monkeypatch.setattr(gunluk, "_gunluk_kayit_ayarla", lambda: None)
    monkeypatch.setattr("sys.argv", ["gunluk"])
    with pytest.raises(SystemExit) as cikis:
        gunluk.main()
    assert cikis.value.code == 2


def test_is_akisinda_sessiz_hata_yok():
    metin = (config.KOK_DIZIN / ".github" / "workflows" / "gunluk.yml").read_text(encoding="utf-8")
    assert not re.search(r'\|\| echo "(?!::(warning|error)::)', metin)
    assert "python -m src.ileri_test.denetim" in metin
