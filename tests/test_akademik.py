"""Akademik günlük ve rapor: sayılar kayıtlardan mı geliyor, geçmiş rapor korunuyor mu, uyuşmazlık bildiriliyor mu."""

import json
import re

import numpy as np
import pandas as pd
import pytest

from src import config
from src.ileri_test import akademik, kayit, makale, posta

GUN = pd.Timestamp("2026-12-25")   # cuma
KODLAR = config.hisse_evreni()[:40]


def _z(s):
    return pd.Timestamp(s, tz="Europe/Istanbul")


@pytest.fixture
def ortam(tmp_path):
    """4 model, 1-25 Aralık her iş günü kayıtlı (v2 için 10 Aralık eksik); fiyatlar rastgele yürüyüş."""
    u = np.random.default_rng(0)
    g = pd.bdate_range("2026-09-01", GUN)
    def fiyat(n):
        k = 100 * np.cumprod(1 + u.normal(0, 0.02, n))
        a = k * (1 + u.normal(0, 0.003, n))
        return pd.DataFrame({"acilis": a, "kapanis": k, "duz_acilis": a, "duz_kapanis": k, "hacim": 1.0, "bolunme": 0.0}, index=g)
    veri = {f"{k}.IS": fiyat(len(g)) for k in KODLAR}
    for i, v in enumerate(("", "v2", "v3", "v4")):
        for d in pd.bdate_range("2026-12-01", GUN):
            if v == "v2" and d == pd.Timestamp("2026-12-10"):
                continue
            p = u.uniform(0.35, 0.7, len(KODLAR))
            t = pd.DataFrame({"kod": KODLAR, "yukselis_olasiligi": p, "sinyal": np.where(p > 0.6, "güçlü al", np.where(p > 0.5, "zayıf al", "al değil"))})
            kayit.tahmin_kaydet(t, d, v or "v1", simdi=_z(f"{d:%Y-%m-%d} 19:40"), dizin=tmp_path / "it" / v if v else tmp_path / "it")
    kok = tmp_path / "it"
    rapor = tmp_path / "akademik-rapor.md"
    rapor.write_text(makale.YOL.read_text(encoding="utf-8"), encoding="utf-8")
    haber = pd.DataFrame({"kap_no": [1, 2], "kod": KODLAR[:2], "zaman": pd.to_datetime(["2026-12-25 10:00", "2026-12-25 19:50"]), "baslik": ["Sermaye Artırımı", "x"],
                          "durum": "etiketlendi", "etiket": "olumlu"})
    modeller, sorunlar = posta.durum_topla(GUN, veri, kok)
    ek = dict(gun=GUN, simdi=_z("2026-12-25 19:45"), modeller=modeller, sorunlar=sorunlar, veri=veri, endeks=fiyat(len(g)), kur=fiyat(len(g)), makro=None,
              haberler=haber, kok=kok, dizin=tmp_path / "gunluk", rapor_yolu=rapor, commitler=[])
    return ek


def test_butun_bolumler_ve_cuma_eki(ortam):
    m, dosyalar = posta.akademik_ekle(yazilsin=True, **ortam)
    for b in ("1. Künye", "2. Veri durumu", "3. Bugünkü tahminler", "4. Bugün sonuçlanan", "5. Birikimli", "6. Piyasa", "7. Geliştirme", "8. Makaleye not", "Haftalık özet"):
        assert b in m
    assert not re.search(r"\bnan\b", m, re.I) and "Akademik raporda bugün değişenler" in m
    assert dosyalar[0].read_text(encoding="utf-8") == m
    assert "| 2026-12-10 | v2 | yok (neden henüz kaydedilmedi) |" in m
    assert "1 toplandı" in m and "Sermaye Artırımı" in m       # 19:35'ten sonraki haber ertesi güne kalır


def test_sayilar_bagimsiz_hesapla_ayni(ortam):
    """4. ve 5. bölüm ölçüleri, fiyatlardan baştan hesaplanan değerlerle aynı olmalı."""
    veri, e = ortam["veri"], ortam["endeks"]
    r = []
    for d in kayit.zinciri_oku(ortam["kok"])["tarih"]:
        t = pd.read_csv(ortam["kok"] / "tahminler" / f"{d}.csv")
        for k, p in zip(t["kod"], t["yukselis_olasiligi"]):
            a = veri[f"{k}.IS"]["duz_acilis"]
            i = list(a.index).index(pd.Timestamp(d))
            if i + 6 < len(a):
                r.append((d, p, a.iloc[i + 6] / a.iloc[i + 1] - 1))
    r = pd.DataFrame(r, columns=["d", "p", "g"])
    son = r[r["d"] == r["d"].max()]
    b = akademik.olc(akademik.sonuclananlar(GUN, ortam["modeller"])["v1"], e)
    _, o = akademik.birikimli(GUN, ortam["modeller"], e)
    for q, x in ((b, son), (o["v1"], r)):
        assert q["tahmin"] == len(x) and q["gun"] == x["d"].nunique()
        assert q["dogruluk"] == pytest.approx(((x["p"] > 0.5) == (x["g"] > 0)).mean())
        assert q["hep_yukselir"] == pytest.approx((x["g"] > 0).mean()) and q["hep_duser"] == pytest.approx((x["g"] <= 0).mean())
        gl = x[x["p"] > 0.6]
        assert q["guclu"] == len(gl) and q["guclu_net"] == pytest.approx(gl["g"].mean() - 0.003)
        auc = [np.mean([a > c for a in z.loc[z["g"] > 0, "p"] for c in z.loc[z["g"] <= 0, "p"]]) for _, z in x.groupby("d")]
        assert q["auc"] == pytest.approx(np.nanmean(auc))
    a = e["duz_acilis"]
    assert b["xu100"] == pytest.approx(a.iloc[-1] / a.iloc[-6] - 1)


def test_ortak_gunler_yalniz_hepsinin_bitenleri(ortam):
    s, o = akademik.birikimli(GUN, ortam["modeller"], ortam["endeks"])
    assert o["v1"]["gun"] == o["v2"]["gun"] + 1
    satir = [x for x in s if x.startswith("| v1-v4 |")]
    assert len(satir) == 4 and all(f"| {o['v2']['gun']} |" in x for x in satir)


def test_guven_araligi():
    assert akademik.auc_araligi(pd.Series([0.5] * 9)) is None and "yok" in akademik.aralik(pd.Series([0.5] * 9))
    x = pd.Series(np.random.default_rng(1).normal(0.52, 0.05, 60))
    assert "az gün: 11" in akademik.aralik(x[:11]) and "az gün" not in akademik.aralik(x)
    a, b = akademik.auc_araligi(x)
    assert a < x.mean() < b and akademik.auc_araligi(x) == (a, b)     # aynı veri aynı aralığı verir


def test_gecmis_rapor_degismez(tmp_path):
    yol, _ = akademik.yaz(GUN, "ilk", tmp_path)
    assert akademik.yaz(GUN, "ikinci", tmp_path) == (yol, "ilk") and yol.read_text(encoding="utf-8") == "ilk"


def test_sonuc_yoksa_nedeni_yazilir(ortam):
    ilk = pd.Timestamp("2026-12-01")
    m = {ad: {**x, "sonuc": x["sonuc"][x["sonuc"]["tahmin_tarihi"] == ilk]} for ad, x in ortam["modeller"].items()}
    assert "yok (çıkışı bugüne denk gelen" in "\n".join(akademik.bugun_sonuclanan(ilk, m, ortam["endeks"]))
    assert "yok (henüz sonuçlanan" in "\n".join(akademik.birikimli(ilk, m, ortam["endeks"])[0])


def test_makale_canli_yenilenir_gecmis_uyusmazligi_bildirilir(ortam):
    metin, degisen, uyari = makale.guncelle(GUN, ortam["modeller"], ortam["endeks"], ortam["rapor_yolu"], dizin=ortam["dizin"])
    assert uyari == [] and degisen and "<!--c:tarih-->25.12.2026<!--/-->" in metin
    ortam["rapor_yolu"].write_text(metin, encoding="utf-8")
    assert makale.guncelle(GUN, ortam["modeller"], ortam["endeks"], ortam["rapor_yolu"], dizin=ortam["dizin"])[1] == []     # ikinci kez değişiklik yok
    ortam["rapor_yolu"].write_text(re.sub(r"(<!--g:v1\.auc-->)[^<]+", r"\g<1>99,99", metin, count=1), encoding="utf-8")
    yeni, _, uyari = makale.guncelle(GUN, ortam["modeller"], ortam["endeks"], ortam["rapor_yolu"], dizin=ortam["dizin"])
    assert len(uyari) == 1 and "99,99" in uyari[0] and "99,99" in yeni      # bildirilir, kendiliğinden değiştirilmez


def test_makale_kurallari():
    """Özet uzunluğu, kaynakça-atıf eşleşmesi, yasak ifadeler, geçmiş sayılar."""
    m = makale.YOL.read_text(encoding="utf-8")
    duz = re.sub(r"<!--.*?-->", "", m)
    tr = duz.split("## 1. Özet")[1].split("**Anahtar kelimeler")[0]
    en = duz.split("### Abstract")[1].split("**Keywords")[0]
    assert all(150 <= len(x.split()) <= 250 for x in (tr, en)), (len(tr.split()), len(en.split()))
    govde, kaynakca = duz.split("### Kaynakça")[0], duz.split("### Kaynakça")[1].split("### Ek A")[0]
    eserler = re.findall(r"^([A-ZÇĞİÖŞÜ][^,\n]+), .*?\((\d{4})\)", kaynakca, re.M)
    assert len(eserler) == 11 and all(re.search(rf"{ad}[^\n(]*\({yil}\)", govde) for ad, yil in eserler)
    assert not re.search("kanıtladı|çok başarılı", duz, re.I)
    j = json.loads(makale.GECMIS.read_text(encoding="utf-8"))
    for ad, en_mi, deger in ((x[2], bool(x[3]), x[4]) for x in makale.ISARET.finditer(m) if x[1] == "g"):
        deger = deger.replace(",", "") if en_mi else deger.replace(".", "").replace(",", ".")
        assert float(deger) == pytest.approx(makale.gecmis_deger(j, ad), abs=0.051), ad


def test_kural_cumleleri_sayilarla_ayni():
    q = lambda d, h: {"dogruluk": d, "hep_yukselir": h, "hep_duser": 1 - h}
    o, g = {"v1": q(.52, .448), "v2": q(.531, .439), "v4": q(.54, .60)}, pd.Timestamp("2026-12-30")
    assert akademik.kural_cumlesi(g, o) == ('30.12.2026 itibarıyla doğruluk v1 ve v2 için "hep yükselir" kuralının üstünde, "hep düşer" kuralının altında; '
                                            'v4 için "hep yükselir" kuralının altında, "hep düşer" kuralının üstünde kaldı. '
                                            'Biten günlerde basit kuralların iyi olanı v1 ve v2 için "hep düşer"; v4 için "hep yükselir" idi.')
    assert "hiçbir modelde" in akademik.as4_cumlesi(g, o) and "yalnız v1 için" in akademik.as4_cumlesi(g, o | {"v1": q(.57, .448)})


def test_binlik_ayirici():
    assert akademik.n(1299) == "1.299" and akademik.n(700) == "700"
    assert [makale._bicim(119425, 0, en) for en in (False, True)] == ["119.425", "119,425"] and makale._bicim(-0.3444, 2, False) == "-0,34"


def test_html_tablo_ve_kacis():
    h = akademik.html_yap("# B\n\n- a **b** <x>\n\n| A | B |\n|---|---|\n| 1 | `c` |\n")
    assert h.count("<tr>") == 2 and "<b>b</b>" in h and "&lt;x&gt;" in h and h.count("<ul>") == h.count("</ul>") == 1 and h.count("<table") == h.count("</table>") == 1


def test_kopyalar_ayri_bolumde(ortam):
    """Kopyalar ana tablolara karışmaz; donmuş modelle ortak günlerde karşılaştırılır."""
    kok = ortam["kok"]
    for d in pd.bdate_range("2026-12-14", GUN):
        kayit.tahmin_kaydet(pd.read_csv(kok / "v3" / "tahminler" / f"{d:%Y-%m-%d}.csv"), d, "haftalik/v3", simdi=_z(f"{d:%Y-%m-%d} 19:45"), dizin=kok / "haftalik" / "v3")
    ortam["modeller"], _ = posta.durum_topla(GUN, ortam["veri"], kok)
    m, _ = posta.akademik_ekle(yazilsin=False, **ortam)
    satir = [x for x in m.splitlines() if x.startswith("| haftalik/v3 |")]
    assert len(satir) == 1 and "## Öğrenen kopyalar (deneme)" in m
    h = [x.strip() for x in satir[0].split("|")]
    assert h[6] == "4" and h[7] == h[8] and h[9] == h[10]          # aynı tahminler, aynı ölçüler
    assert "v1, v2, v3, v4 modellerinin" in m
    ekler = posta.ayrintilar(GUN, ortam["modeller"])
    assert [b for b, _ in ekler if "isabet (" in b] == ["Sonucu belli olan son günler: isabet (Donmuş)", "Sonucu belli olan son günler: isabet (Haftalık)"]
