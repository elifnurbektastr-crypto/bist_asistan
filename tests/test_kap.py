"""KAP haberleri: liste dönüşümü, tekrar çalıştırma, kaçan günü tamamlama, hata dayanıklılığı, kurallar."""

import httpx
import pandas as pd
import pytest

from src.data import kap

EVREN = {"AAA", "BBB"}
SIMDI = pd.Timestamp("2026-12-14 13:00:00")


def ham(no, baslik, kod="AAA", saat="14.12.2026 12:00:00", **ek):
    return {"disclosureIndex": no, "subject": baslik, "stockCodes": kod, "relatedStocks": None, "publishDate": saat,
            "disclosureClass": "ODA", "summary": "özet", **ek}


def sayfa(no, metin):
    return f'<html><div class="notification-body-scale-{no}"><p>{metin}</p></div></html>'


class SahteKap:
    """Yavas yerine geçer: ağ yok, istekleri sayar."""

    def __init__(self, gunler, sayfalar=None, hata=False):
        self.gunler, self.sayfalar, self.hata, self.listeler, self.metinler = gunler, sayfalar or {}, hata, [], []

    def istek(self, yontem, yol, **ek):
        if yontem == "POST":
            self.listeler.append(ek["json"]["fromDate"])
            return httpx.Response(200, json=self.gunler.get(ek["json"]["fromDate"], []))
        no = int(yol.rsplit("/", 1)[1])
        self.metinler.append(no)
        if self.hata:
            raise httpx.ConnectTimeout("zaman aşımı")
        return httpx.Response(200, text=self.sayfalar[no])


def test_satirlar_evren_ve_tur():
    t = kap.satirlar([ham(1, "Özel Durum Açıklaması (Genel)", "AAA, BBB, CCC"), ham(2, "Genel Kurul İşlemlerine İlişkin Bildirim"),
                      ham(3, "Kredi Derecelendirmesi", "CCC"), ham(4, "Pay Bazında Devre Kesici Bildirimi", disclosureClass="DKB"),
                      ham(5, "Kredi Derecelendirmesi", None, relatedStocks="BBB")], EVREN, SIMDI)
    assert list(zip(t["kap_no"], t["kod"])) == [(1, "AAA"), (1, "BBB"), (2, "AAA"), (5, "BBB")]
    assert t["durum"].tolist() == ["model gerekir", "model gerekir", "rutin", "bekliyor"]
    assert t["etiket"].tolist() == ["", "", "nötr", ""]


def test_guncelle_etiketler_ve_tekrar_calisinca_degismez():
    k = SahteKap({"2026-12-14": [ham(7, "Kar Payı Dağıtım İşlemlerine İlişkin Bildirim")]},
                 {7: sayfa(7, "Nakit Kar Payı Ödeme Şekli: 2 Taksit")})
    t = kap.guncelle(None, EVREN, SIMDI, k)
    assert t.loc[0, ["etiket", "durum"]].tolist() == ["olumlu", "etiketlendi"]
    t2 = kap.guncelle(t, EVREN, SIMDI + pd.Timedelta(minutes=15), k)
    pd.testing.assert_frame_equal(t, t2)
    assert k.metinler == [7]          # aynı metin ikinci kez indirilmez


def test_kacan_gunler_tamamlanir_ama_sinirli():
    t = kap.guncelle(None, EVREN, SIMDI, SahteKap({"2026-12-14": [ham(1, "Dava")]}))
    k = SahteKap({"2026-12-15": [ham(2, "Dava", saat="15.12.2026 10:00:00")]})
    t = kap.guncelle(t, EVREN, SIMDI + pd.Timedelta(days=2), k)
    assert k.listeler == ["2026-12-14", "2026-12-15", "2026-12-16"] and set(t["kap_no"]) == {1, 2}
    k = SahteKap({})
    kap.guncelle(t, EVREN, SIMDI + pd.Timedelta(days=40), k)
    assert len(k.listeler) == kap.GERI_GUN + 1


def test_kap_hata_verince_zorlanmaz_ve_uc_denemede_birakilir():
    k = SahteKap({"2026-12-14": [ham(1, "Kredi Derecelendirmesi"), ham(2, "Kredi Derecelendirmesi", saat="14.12.2026 11:00:00")]}, hata=True)
    t = kap.guncelle(None, EVREN, SIMDI, k)
    assert k.metinler == [1]          # ilk hatadan sonra o çalışmada başka metin istenmez
    for _ in range(2):
        t = kap.guncelle(t, EVREN, SIMDI, k)
    assert t.set_index("kap_no")["durum"].to_dict() == {1: "alinamadi", 2: "bekliyor"}


def test_govde_yoksa_etiket_uydurulmaz():
    k = SahteKap({"2026-12-14": [ham(1, "Kredi Derecelendirmesi")]}, {1: "<html>Çok fazla istek</html>"})
    t = kap.guncelle(None, EVREN, SIMDI, k)
    assert t.loc[0, "durum"] == "bekliyor" and t.loc[0, "etiket"] == ""


def test_istekler_arasi_bekleme(monkeypatch):
    uykular = []
    monkeypatch.setattr(kap.httpx, "request", lambda *a, **k: httpx.Response(200, request=httpx.Request("GET", "https://x")))
    y = kap.Yavas(uykular.append)
    for _ in range(3):
        y.istek("GET", "/x")
    assert len(uykular) == 2 and all(2.5 < u <= 5 for u in uykular)


@pytest.mark.parametrize("metin, beklenen", [
    ("Şirketimizin uzun vadeli ulusal kredi notu AA- seviyesinden AA seviyesine yükseltilmiştir.", "olumlu"),
    ("Şirketimizin kredi notu BBB seviyesinden BB+ seviyesine düşürülmüştür.", "olumsuz"),
    ("Şirketimizin kredi notu AA olarak teyit edilmiştir.", "nötr"),
])
def test_kredi_kurali(metin, beklenen):
    assert kap.etiketle("kredi derecelendirmesi", "Kredi Derecelendirmesi", sayfa(1, metin))[0] == beklenen
