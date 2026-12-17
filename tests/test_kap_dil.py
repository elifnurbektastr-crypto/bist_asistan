"""KAP dil modeli etiketleri: bekleyen seçimi, gösterim birleştirme, kural/dil modeli ayrımı, kural etiketine dokunmama."""

import httpx
import pandas as pd

from src.data import kap, kap_dil

SIMDI = pd.Timestamp("2026-12-17 20:00:00")


def haberler():
    return pd.DataFrame({
        "kap_no": [1, 2, 2, 3, 4], "kod": ["AAA", "AAA", "BBB", "AAA", "BBB"],
        "zaman": pd.to_datetime(["2026-12-15 10:00", "2026-12-16 10:00", "2026-12-16 10:00", "2026-12-16 11:00", "2026-12-16 12:00"]),
        "tur": ["kâr payı", "özel durum açıklaması", "özel durum açıklaması", "rutin", "özel durum açıklaması"],
        "baslik": ["Kar Payı", "Özel Durum Açıklaması (Genel)", "Özel Durum Açıklaması (Genel)", "Genel Kurul", "Özel Durum Açıklaması (Genel)"],
        "etiket": ["olumlu", "", "", "nötr", ""], "durum": ["etiketlendi", "model gerekir", "model gerekir", "rutin", "model gerekir"]})


def test_bekleyenler_bildirim_basina_bir_ve_etiketlileri_atlar():
    b = kap_dil.bekleyenler(haberler(), None)
    assert list(b["kap_no"]) == [4, 2]
    eski = pd.DataFrame({"kap_no": [4], "etiket": ["olumsuz"], "kaynak": ["dil modeli"]})
    assert list(kap_dil.bekleyenler(haberler(), eski)["kap_no"]) == [2]


def test_gosterim_kural_etiketini_ezmez_ve_eksikleri_bekliyor_yapar():
    dm = pd.DataFrame({"kap_no": [1, 4], "etiket": ["olumsuz", "olumsuz"], "kaynak": ["dil modeli", "dil modeli"]})
    h = haberler()
    t = kap_dil.gosterim_etiketi(h, dm)
    assert list(t["goster"]) == ["olumlu", "bekliyor", "bekliyor", "nötr", "olumsuz"]
    assert list(t["kaynak"]) == ["kural", "", "", "kural", "dil modeli"]
    assert list(h["etiket"]) == ["olumlu", "", "", "nötr", ""]          # v3'ün okuduğu sütun değişmedi


class SahteKap:
    def __init__(self, sayfalar, hata_no=None):
        self.sayfalar, self.hata_no, self.istenen = sayfalar, hata_no, []

    def istek(self, yontem, yol, **ek):
        no = int(yol.rsplit("/", 1)[1])
        self.istenen.append(no)
        if no == self.hata_no:
            raise httpx.ConnectTimeout("zaman aşımı")
        return httpx.Response(200, text=f'<div class="notification-body-scale-{no}"><p>{self.sayfalar[no]}</p></div>')


def test_calistir_dil_modeline_metin_gonderir_ve_sonucu_birlestirir(monkeypatch):
    gonderilen = []

    def sahte_model(maddeler):
        gonderilen.extend(maddeler)
        return [{"kap_no": m["kap_no"], "etiket": "olumlu", "kaynak": "dil modeli", "p_olumlu": 0.8, "p_olumsuz": 0.1,
                 "p_notr": 0.1, "uc_sira_ayni": True, "surum": "v3-test"} for m in maddeler]

    monkeypatch.setattr(kap_dil, "dil_modeli", sahte_model)
    t = kap_dil.calistir(haberler(), None, SahteKap({2: "Yeni fabrika açıldı.", 4: "Sözleşme imzalandı."}), SIMDI)
    assert sorted(m["kap_no"] for m in gonderilen) == [2, 4]
    assert {m["tam"] for m in gonderilen} == {"Yeni fabrika açıldı.", "Sözleşme imzalandı."}
    assert set(t["kap_no"]) == {2, 4} and set(t["etiket"]) == {"olumlu"} and (t["zaman"] == SIMDI).all()


def test_kap_hata_verince_durur_ve_eldekiler_kalir(monkeypatch):
    monkeypatch.setattr(kap_dil, "dil_modeli", lambda m: [])
    sahte = SahteKap({2: "metin"}, hata_no=4)
    eski = pd.DataFrame({"kap_no": [9], "etiket": ["nötr"], "kaynak": ["dil modeli"]}).reindex(columns=kap_dil.SUTUNLAR)
    t = kap_dil.calistir(haberler(), eski, sahte, SIMDI)
    assert sahte.istenen == [4]                 # ilk istek hata verdi, KAP zorlanmadı
    assert list(t["kap_no"]) == [9]


def test_dil_modeli_yoksa_acik_hata(monkeypatch, tmp_path):
    monkeypatch.setattr(kap_dil, "ETIKETLEYICI", tmp_path / "yok")
    try:
        kap_dil.dil_modeli([{"kap_no": 1, "baslik": "b", "tam": "t", "ozet": None}])
    except RuntimeError as h:
        assert "bulunamadı" in str(h)
    else:
        raise AssertionError("hata bekleniyordu")
    assert kap.KLASOR != kap_dil.KLASOR         # v3'ün okuduğu klasöre yazılmaz
