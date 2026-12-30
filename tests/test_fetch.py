"""fetch.py'deki saf dönüşümlerin testleri."""

import pandas as pd
import pytest

from src.data.fetch import (_evds_tablosunu_duzenle, artimli_birlestir, standartlastir,
                            tamamlanmamis_cubugu_at)


def test_ham_fiyat_bolunme_oncesi_geri_kazanilir(yf_ornek):
    df = standartlastir(yf_ornek)
    assert df["kapanis"].tolist() == pytest.approx([100, 102, 104, 52, 53, 54, 55, 56])


def test_ham_hacim_bolunme_oncesi_geri_kazanilir(yf_ornek):
    df = standartlastir(yf_ornek)
    assert df["hacim"].tolist() == pytest.approx([1000] * 8)


def test_temettu_o_gunku_ve_bugunku_baz(yf_ornek):
    df = standartlastir(yf_ornek)
    assert df.loc["2024-01-03", "temettu"] == pytest.approx(2.0)      # gerçekte ödenen
    assert df.loc["2024-01-03", "temettu_duz"] == pytest.approx(1.0)  # bugünkü hisse bazında
    assert df.loc["2024-01-09", "temettu"] == pytest.approx(1.0)


def test_duzeltilmis_seride_bolunme_sicramasi_yok(yf_ornek):
    df = standartlastir(yf_ornek)
    getiri = df["duz_kapanis"].pct_change().dropna()
    assert getiri.abs().max() < 0.05   # ham seride bölünme günü -%50


def test_saat_dilimi_atilir_ve_siralanir(yf_ornek):
    df = standartlastir(yf_ornek.iloc[::-1])
    assert df.index.tz is None
    assert df.index.is_monotonic_increasing
    assert df.index[0] == pd.Timestamp("2024-01-02")


def test_eksik_aksiyon_sutunlari_sifirla_doldurulur(yf_ornek):
    df = standartlastir(yf_ornek.drop(columns=["Dividends", "Stock Splits", "Adj Close"]))
    assert (df["temettu"] == 0).all() and (df["bolunme"] == 0).all()


@pytest.mark.parametrize("saat, satir", [("15:00", 7), ("19:00", 8)])
def test_tamamlanmamis_cubuk(yf_ornek, saat, satir):
    df = standartlastir(yf_ornek)
    simdi = pd.Timestamp(f"2024-01-11 {saat}", tz="Europe/Istanbul")
    assert len(tamamlanmamis_cubugu_at(df, simdi)) == satir


def test_artimli_birlestirme_uyumlu_veri(yf_ornek):
    df = standartlastir(yf_ornek)
    eski, yeni = df.iloc[:7], df.iloc[5:]
    birlesik = artimli_birlestir(eski, yeni)
    pd.testing.assert_frame_equal(birlesik, df)


def test_artimli_birlestirme_fiyat_farkinda_tam_indirme_ister(yf_ornek):
    df = standartlastir(yf_ornek)
    yeni = df.iloc[5:].copy()
    yeni["duz_kapanis"] *= 0.97   # yeni temettü yüzünden geçmiş düzeltme değişmiş gibi
    assert artimli_birlestir(df.iloc[:7], yeni) is None


def test_artimli_birlestirme_yeni_bolunmede_tam_indirme_ister(yf_ornek):
    df = standartlastir(yf_ornek)
    # eski veri 4. güne kadar; yeni parçada 5.01 bölünmesi var
    assert artimli_birlestir(df.iloc[:3], df.iloc[1:]) is None


def test_evds_aylik_tarih_ve_yayin_tarihi():
    ham = pd.DataFrame({"Tarih": ["2024-1", "2024-2"], "TP_FG_J0": ["1984.02", "2073.94"]})
    df = _evds_tablosunu_duzenle(ham, "TP.FG.J0", "tufe")
    assert df.index[0] == pd.Timestamp("2024-01-01")
    assert df["tufe"].iloc[1] == pytest.approx(2073.94)
    assert df["tufe_yayin_tarihi"].iloc[0] == pd.Timestamp("2024-02-03")


def test_devre_kesici_ust_uste_basarisizlikta_durur(monkeypatch, yf_ornek):
    from src.data import fetch
    denenen = []

    def sahte_indir(sembol, baslangic):
        denenen.append(sembol)
        return yf_ornek if sembol == "A" else None

    monkeypatch.setattr(fetch, "_tek_indir", sahte_indir)
    monkeypatch.setattr(fetch.time, "sleep", lambda _: None)
    sonuc = fetch._indir(["A", "B", "C", "D", "E", "F"], "2024-01-01")
    assert list(sonuc) == ["A"]
    assert denenen == ["A", "B", "C", "D"]   # 3 başarısızlıktan sonra E ve F denenmez


def test_tatil_satirlari_atilir_kur_serisine_dokunulmaz(yf_ornek):
    from src.data.fetch import tatil_satirlarini_at
    df = standartlastir(yf_ornek)
    df.loc["2024-01-08", "hacim"] = 0
    assert pd.Timestamp("2024-01-08") not in tatil_satirlarini_at(df).index
    kur = df.assign(hacim=0.0)   # döviz kurunda hacim hiç yok
    assert len(tatil_satirlarini_at(kur)) == len(kur)


def test_islemleri_iptal_edilen_gun_atilir_kurda_kalir(yf_ornek):
    """8.2.2023'te borsadaki işlemler iptal edildi; Yahoo o günü küçük bir hacimle veriyor."""
    from src.data.fetch import tatil_satirlarini_at
    df = standartlastir(yf_ornek)
    iptal = pd.Timestamp("2023-02-08")
    df.index = pd.DatetimeIndex([iptal - pd.Timedelta(days=1), iptal, *pd.bdate_range("2023-02-15", periods=len(df) - 2)], name="tarih")
    df["hacim"] = 1000.0
    df.loc[iptal, "hacim"] = 57
    temiz = tatil_satirlarini_at(df)
    assert iptal not in temiz.index and len(temiz) == len(df) - 1
    assert iptal in tatil_satirlarini_at(df.assign(hacim=0.0)).index   # döviz piyasası o gün açıktı


def test_endeksin_hacmi_gelmemis_son_gunu_atilmaz(yf_ornek):
    """Yahoo endeks hacmini geç dolduruyor: son gün korunur, aradaki tatil yine atılır."""
    from src.data.fetch import tatil_satirlarini_at
    df = standartlastir(yf_ornek)
    df.loc["2024-01-08", "hacim"] = 0
    df.loc[df.index[-1], "hacim"] = 0
    assert df.index[-1] not in tatil_satirlarini_at(df).index          # hisse: eski davranış
    endeks = tatil_satirlarini_at(df, son_satiri_koru=True)
    assert endeks.index[-1] == df.index[-1]
    assert pd.Timestamp("2024-01-08") not in endeks.index


def test_hacmi_sinirdan_tasan_gun_atilmaz_gercek_tatil_atilir(yf_ornek):
    """Yahoo 2^31 lotu aşan hacmi 0 veriyor: fiyatı oynamış gün korunur, sabit fiyatlı tatil atılır."""
    from src.data.fetch import HACIM_SINIRI, tatil_satirlarini_at
    df = standartlastir(yf_ornek)
    df["hacim"] = 1.5e9
    tasan, tatil = pd.Timestamp("2024-01-09"), pd.Timestamp("2024-01-08")
    df.loc[[tasan, tatil], "hacim"] = 0
    df.loc[tatil, ["yuksek", "dusuk"]] = df.loc[tatil, "kapanis"]
    temiz = tatil_satirlarini_at(df)
    assert temiz.loc[tasan, "hacim"] == HACIM_SINIRI
    assert tatil not in temiz.index
    pd.testing.assert_frame_equal(tatil_satirlarini_at(temiz), temiz)   # okurken ikinci kez uygulanır


def test_tasma_onarimi_bir_kez_istenir(yf_ornek):
    from src.data.fetch import HACIM_SINIRI, tasma_onarimi_gerekli_mi
    df = standartlastir(yf_ornek)
    assert tasma_onarimi_gerekli_mi("SASA.IS", df)
    assert not tasma_onarimi_gerekli_mi("THYAO.IS", df)
    df.loc["2024-01-09", "hacim"] = HACIM_SINIRI
    assert not tasma_onarimi_gerekli_mi("SASA.IS", df)


def test_kaynakta_kaybolan_gun_onbellekten_korunur(yf_ornek):
    from src.data.fetch import kayip_gunleri_koru
    df = standartlastir(yf_ornek)
    gun = pd.Timestamp("2024-01-10")
    eksik = df.drop(gun)
    pd.testing.assert_frame_equal(artimli_birlestir(df.iloc[:7], eksik.iloc[5:]), df, check_freq=False)
    pd.testing.assert_frame_equal(kayip_gunleri_koru(df, eksik), df, check_freq=False)
    olcek_degisti = eksik.assign(duz_kapanis=eksik["duz_kapanis"] * 0.97)
    assert gun not in kayip_gunleri_koru(df, olcek_degisti).index        # yeni temettü: ölçek farklı
    hacimsiz = df.copy()
    hacimsiz.loc[gun, "hacim"] = 0
    assert gun not in kayip_gunleri_koru(hacimsiz, eksik).index          # endekste korunan son gün tatilmiş


def test_evds_parcalari_bosluksuz_ve_cakismasiz():
    from src.data.fetch import evds_parcalari
    parcalar = evds_parcalari("2015-01-01", "2021-06-30", 3)
    assert parcalar[0] == (pd.Timestamp("2015-01-01"), pd.Timestamp("2017-12-31"))
    assert parcalar[-1] == (pd.Timestamp("2021-01-01"), pd.Timestamp("2021-06-30"))
    for (_, son), (bas, _) in zip(parcalar, parcalar[1:]):
        assert bas == son + pd.Timedelta(days=1)


def test_ikinci_turda_basarisiz_semboller_yeniden_denenir(monkeypatch, yf_ornek):
    from src.data import fetch
    deneme_sayisi = {}

    def sahte_indir(sembol, baslangic):
        deneme_sayisi[sembol] = deneme_sayisi.get(sembol, 0) + 1
        if sembol == "A" and deneme_sayisi[sembol] == 1:
            return None          # ilk istek boş, ikincisi gelir
        return yf_ornek

    monkeypatch.setattr(fetch, "_tek_indir", sahte_indir)
    monkeypatch.setattr(fetch.time, "sleep", lambda _: None)
    assert set(fetch._indir(["A", "B", "C"], "2024-01-01")) == {"A", "B", "C"}
    assert deneme_sayisi == {"A": 2, "B": 1, "C": 1}


def test_tek_indir_aksiyon_sutunu_olmayan_endeksi_kabul_eder(monkeypatch, yf_ornek):
    from src.data import fetch
    endeks = yf_ornek.drop(columns=["Dividends", "Stock Splits"])

    class SahteTicker:
        def __init__(self, sembol): pass
        def history(self, **kw): return endeks

    monkeypatch.setattr(fetch.yf, "Ticker", SahteTicker)
    assert fetch._tek_indir("XU100.IS", "2024-01-01") is not None


@pytest.mark.parametrize("yazma, simdi, beklenen", [
    ("2024-01-11 15:00", "2024-01-11 16:00", True),    # seans sürerken: gün içi önbellek yeterli
    ("2024-01-11 15:00", "2024-01-11 19:00", False),   # seans kapandı, önbellek kapanıştan önce
    ("2024-01-11 18:45", "2024-01-11 19:00", True),    # kapanıştan sonra yazılmış
    ("2024-01-10 20:00", "2024-01-11 08:00", False),   # dünden kalma
])
def test_onbellek_tazeligi_seans_kapanisina_gore(tmp_path, monkeypatch, yazma, simdi, beklenen):
    from src.data import cache, fetch
    tz = "Europe/Istanbul"
    monkeypatch.setattr(cache, "guncelleme_tarihi",
                        lambda *a, **k: pd.Timestamp(yazma, tz=tz).tz_convert("UTC"))
    assert fetch._bugun_guncellendi_mi("X", simdi=pd.Timestamp(simdi, tz=tz)) == beklenen


def test_cevrimdisi_internete_gitmez(tmp_path, monkeypatch, yf_ornek):
    from src.data import cache, fetch
    cache.yaz(standartlastir(yf_ornek), "AAA.IS", dizin=tmp_path)
    monkeypatch.setattr(fetch, "_indir", lambda *a, **k: pytest.fail("internete gidilmemeli"))
    veri = fetch.fiyat_verisi(["AAA", "YOK"], dizin=tmp_path, cevrimdisi=True)
    assert list(veri) == ["AAA.IS"]


@pytest.mark.parametrize("simdi, beklenen", [
    ("2026-11-26 12:00", "2026-11-25"),   # Perşembe, seans sürüyor -> dünkü kapanış
    ("2026-11-26 19:30", "2026-11-26"),   # Perşembe akşam -> bugünkü kapanış
    ("2026-11-28 15:00", "2026-11-27"),   # Cumartesi -> Cuma
    ("2026-11-30 09:00", "2026-11-27"),   # Pazartesi sabah -> Cuma
])
def test_beklenen_son_gun(simdi, beklenen):
    from src.data.fetch import beklenen_son_gun
    assert beklenen_son_gun(pd.Timestamp(simdi, tz="Europe/Istanbul")) == pd.Timestamp(beklenen)


def test_onbellek_guncelligi_icerige_bakar(yf_ornek):
    from src.data.fetch import onbellek_guncel_mi
    df = standartlastir(yf_ornek)   # son gün 2024-01-11 (Perşembe)
    tz = "Europe/Istanbul"
    assert onbellek_guncel_mi(df, pd.Timestamp("2024-01-11 20:00", tz=tz))
    assert onbellek_guncel_mi(df, pd.Timestamp("2024-01-12 11:00", tz=tz))       # Cuma seans içi
    assert not onbellek_guncel_mi(df, pd.Timestamp("2024-01-12 19:00", tz=tz))   # Cuma kapanışı eksik
    assert not onbellek_guncel_mi(None)
