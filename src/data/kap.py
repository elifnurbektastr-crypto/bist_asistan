"""KAP haberleri: BIST 100 şirketlerinin bildirimlerini otomatik toplar ve kuralla etiketler.

Akış (GitHub'daki zamanlanmış iş, gün içinde 15 dakikada bir):
  1. KAP'ın günlük listesi (gün başına TEK istek); kaçan çalışmalar sonraki çalışmada tamamlanır (en çok 5 gün geriye).
  2. Yalnız yeni ve kuralla etiketlenebilen bildirimlerin metni indirilir (istekler arası 3-5 sn, çalışma başına sınırlı).
  3. data/kap/haberler.parquet → Supabase. Bildirim metni SAKLANMAZ: başlık, kısa özet, etiket ve KAP bağlantısı tutulur.

Etiketler dondurulmuş v3 kurallarından gelir. Serbest metinli haberler dil modeli gerektirir (bulutta yok); etiketsiz kalır.
v1 ve v2 modelleri bu veriyi kullanmaz; v3 yalnız kuralla etiketlenen haberleri kullanır.

Kullanım: python -m src.data.kap --kaydet
"""

import argparse
import logging
import random
import re
import time

import httpx
import pandas as pd
from bs4 import BeautifulSoup

from src import config
from src.data import cache, kap_kural, kap_metin

log = logging.getLogger(__name__)
KLASOR, DOSYA = "kap", "haberler"
KOK_URL = "https://www.kap.org.tr/tr"
BASLIK = {"User-Agent": "Mozilla/5.0", "Accept-Language": "tr"}
GERI_GUN = 5          # kaçan çalışmalarda en çok bu kadar gün geriye bakılır
SAKLA_GUN = 180
METIN_SINIRI = 12     # bir çalışmada en çok bu kadar bildirim metni indirilir; kalanı sonrakine kalır
TAHMIN_ONCESI_SINIR = 40   # akşam tahmininden önceki çalışmada (v3 eksiksiz haber ister)
DENEME_SINIRI = 3
KISA = 1500

# (başlıkta geçen ifade, tür); ilk eşleşen kazanır
TURLER = [
    ("Özel Durum Açıklaması", "özel durum açıklaması"), ("Finansal Tablo ve-veya Dipnot Değişikliği", "finansal rapor"),
    ("Finansal Rapor", "finansal rapor"), ("Kar Payı Dağıtım İşlemlerine", "kâr payı"), ("Kar Payı Avansı", "kâr payı"),
    ("Sermaye Artırımı - Azaltımı", "sermaye artırımı/azaltımı"), ("Yeni İş İlişkisi", "yeni iş ilişkisi"),
    ("İhale Süreci", "ihale süreci/sonucu"), ("Dava", "dava"),
    ("Finansal Duran Varlık", "birleşme/devralma/varlık alım-satımı"), ("Maddi Duran Varlık Alımı", "birleşme/devralma/varlık alım-satımı"),
    ("Maddi Duran Varlık Satımı", "birleşme/devralma/varlık alım-satımı"), ("Birleşme İşlemlerine", "birleşme/devralma/varlık alım-satımı"),
    ("Bölünme İşlemlerine", "birleşme/devralma/varlık alım-satımı"), ("Pay Alım Teklifi", "birleşme/devralma/varlık alım-satımı"),
    ("Kredi Derecelendirmesi", "kredi derecelendirmesi"), ("Geleceğe Dönük Değerlendirmeler", "geleceğe dönük değerlendirmeler"),
    ("Faaliyetlerin Kısmen veya Tamamen Durdurulması", "faaliyet durdurma"), ("Haber ve Söylentilere", "haber ve söylentiler"),
    ("Olağan Dışı Fiyat ve Miktar", "olağandışı fiyat/miktar hareketi"), ("İlişkili Taraf İşlemleri", "ilişkili taraf işlemleri"),
    ("Transfer Görüşme", "spor kulübü"), ("Teknik Yönetime", "spor kulübü"),
]
KURALLI = {"kâr payı", "kredi derecelendirmesi", "ihale süreci/sonucu", "finansal rapor", "sermaye artırımı/azaltımı"}
RUTIN = "rutin"
SUTUNLAR = ["kap_no", "kod", "zaman", "tur", "baslik", "ozet", "etiket", "neden", "durum", "deneme", "ilk_gorulme"]
# durum: rutin | model gerekir (kural yok/karar veremedi) | bekliyor (metni indirilecek) | etiketlendi | alinamadi


def tur_bul(baslik: str) -> str:
    return next((t for ifade, t in TURLER if ifade in baslik), RUTIN)


class Yavas:
    """KAP'a ardışık istekler arasında 3-5 sn bekler; aynı anda tek istek."""

    def __init__(self, uyu=time.sleep):
        self.son, self.uyu = None, uyu

    def istek(self, yontem: str, yol: str, **ek) -> httpx.Response:
        if self.son is not None:
            self.uyu(max(0.0, random.uniform(3, 5) - (time.monotonic() - self.son)))
        try:
            c = httpx.request(yontem, KOK_URL + yol, timeout=40, follow_redirects=True, headers=BASLIK, **ek)
            c.raise_for_status()
            return c
        finally:
            self.son = time.monotonic()


def liste_cek(yavas: Yavas, gun: pd.Timestamp) -> list[dict]:
    """Bir günün bütün şirket bildirimleri (tek istek)."""
    g = f"{gun:%Y-%m-%d}"
    bos = dict.fromkeys(["disclosureClass", "isLate", "mainSector", "sector", "subSector", "marketOid", "index", "bdkReview",
                         "year", "term", "ruleType", "period", "srcCategory"], "")
    govde = {"fromDate": g, "toDate": g, "memberType": "IGS", "mkkMemberOidList": [], "inactiveMkkMemberOidList": [],
             "subjectList": [], "bdkMemberOidList": [], "fromSrc": False, "disclosureIndexList": [], **bos}
    veri = yavas.istek("POST", "/api/disclosure/members/byCriteria", json=govde).json()
    if not isinstance(veri, list):
        raise ValueError(f"KAP beklenmeyen cevap verdi: {str(veri)[:150]}")
    return veri


def satirlar(ham: list[dict], evren: set[str], simdi: pd.Timestamp) -> pd.DataFrame:
    """KAP listesi → (bildirim, hisse) satırları; yalnız evrendeki hisseler, borsa duyuruları (DKB) hariç."""
    cik = []
    for r in ham:
        baslik = (r.get("subject") or "").strip()
        if r.get("disclosureClass") == "DKB" or not baslik or not r.get("disclosureIndex"):
            continue
        # Bildirimi yapan şirket; o evrende değilse bildirimin ilgili gösterdiği hisseler
        kodlar = [set(re.split(r"[,;/\s\[\]]+", str(r.get(a) or "").upper())) & evren for a in ("stockCodes", "relatedStocks")]
        tur = tur_bul(baslik)
        for kod in sorted(kodlar[0] | kodlar[1]):
            cik.append({"kap_no": int(r["disclosureIndex"]), "kod": kod, "zaman": pd.to_datetime(r["publishDate"], format="%d.%m.%Y %H:%M:%S"),
                        "tur": tur, "baslik": baslik, "ozet": (r.get("summary") or "").strip()[:300], "etiket": "nötr" if tur == RUTIN else "",
                        "neden": "", "durum": RUTIN if tur == RUTIN else "bekliyor" if tur in KURALLI else "model gerekir",
                        "deneme": 0, "ilk_gorulme": simdi})
    return pd.DataFrame(cik, columns=SUTUNLAR).drop_duplicates(["kap_no", "kod"])


# Uyarlama: https://github.com/ozanmart/kap (_extract_detail_body_html), Copyright (c) 2026 Ozan Mart, MIT; bkz. THIRD_PARTY_LICENSES
def govde_bul(sayfa: str, no: int) -> str | None:
    """Bildirim sayfasından yalnız bildirimin gövdesi; bulunamazsa None (yanlış metne kural uygulanmaz)."""
    ad = f"notification-body-scale-{no}"
    a = [n for n in BeautifulSoup(sayfa, "lxml").find_all(class_=ad) if "disclosureScrollableAreaScrollBar" not in (n.get("class") or [])]
    return str(max(a, key=lambda n: len(n.get_text(" ", strip=True)))) if a else None


def etiketle(tur: str, baslik: str, html: str) -> tuple[str, str] | None:
    """Dondurulmuş v3 kuralları: (etiket, kural adı) ya da None."""
    tam = kap_metin.form_alanlarini_at(kap_metin.html_metin(html), baslik)
    kisa = kap_metin.kisalt(tam, KISA)
    if tur == "finansal rapor":
        o = kap_metin.ozet_cikar(html)
        try:
            ozet = kap_metin.ozet_satiri(o) if o else None
        except (TypeError, ValueError, AttributeError):   # kâr alanı boş ya da dönem okunamadı
            ozet = None
        if ozet:
            kisa = ozet + "\n" + kap_metin.kisalt(tam, KISA - len(ozet) - 1)
    k = kap_kural.uygula(tur, tam, kisa)
    return (k[0], k[1]) if k else None


def guncelle(eski: pd.DataFrame | None, evren: set[str], simdi: pd.Timestamp, yavas: Yavas,
             metin_siniri: int = METIN_SINIRI, son: pd.Timestamp | None = None) -> pd.DataFrame:
    """Yeni bildirimleri ekler ve bekleyenleri etiketler. Var olan satırların etiketi değişmez."""
    t = eski if eski is not None and len(eski) else pd.DataFrame(columns=SUTUNLAR)
    bugun = simdi.normalize()
    son = son if son is not None else (t["ilk_gorulme"].max() if len(t) else None)   # listenin en son eksiksiz alındığı an
    bas = max(son.normalize(), bugun - pd.Timedelta(days=GERI_GUN)) if son is not None else bugun
    for gun in pd.date_range(bas, bugun):
        yeni = satirlar(liste_cek(yavas, gun), evren, simdi)
        var = set(zip(t["kap_no"], t["kod"]))
        yeni = yeni[[(a, b) not in var for a, b in zip(yeni["kap_no"], yeni["kod"])]]
        if len(yeni):
            t = pd.concat([t, yeni], ignore_index=True) if len(t) else yeni.reset_index(drop=True)
    for no in t.loc[t["durum"] == "bekliyor"].sort_values("zaman", ascending=False)["kap_no"].drop_duplicates().head(metin_siniri):
        m = t["kap_no"] == no
        r = t[m].iloc[0]
        try:
            html = govde_bul(yavas.istek("GET", f"/Bildirim/{no}").text, no)
            if not html:
                raise ValueError("bildirim gövdesi bulunamadı")
            k = etiketle(r["tur"], r["baslik"], html)
            t.loc[m, ["etiket", "neden", "durum"]] = [*k, "etiketlendi"] if k else ["", "", "model gerekir"]
        except (httpx.HTTPError, ValueError) as h:
            t.loc[m, "deneme"] = r["deneme"] + 1
            if r["deneme"] + 1 >= DENEME_SINIRI:
                t.loc[m, "durum"] = "alinamadi"
            log.warning("KAP %s alınamadı: %s", no, type(h).__name__)
            if isinstance(h, httpx.HTTPError):
                break   # KAP yavaşlattıysa zorlamayız; kalanlar sonraki çalışmada
    t = t[t["zaman"] >= bugun - pd.Timedelta(days=SAKLA_GUN)]
    return t.astype({"kap_no": "int64", "deneme": "int64"}).sort_values(["zaman", "kap_no", "kod"], ascending=False).reset_index(drop=True)


def oku() -> pd.DataFrame | None:
    return cache.oku(DOSYA, KLASOR)


def son_kontrol() -> pd.Timestamp | None:
    """KAP listesinin en son hatasız alındığı an (İstanbul saati)."""
    t = cache.oku("kontrol", KLASOR)
    return None if t is None else t["zaman"].iloc[0]


def main() -> None:
    ayr = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ayr.add_argument("--kaydet", action="store_true", help="KAP'tan çek, etiketle, kaydet ve buluta yükle")
    ayr.add_argument("--yerel", action="store_true", help="buluta bağlanma (deneme)")
    ayr.add_argument("--tahmin-oncesi", action="store_true", help="daha çok bildirim metni indir (akşam tahmininden önce)")
    arg = ayr.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    from src import bulut
    bulutlu = not arg.yerel and bool(bulut.ayarlar()["secret"])
    if bulutlu:
        bulut.indir(klasorler=[KLASOR])
    eski, simdi = oku(), pd.Timestamp.now(tz=config.SAAT_DILIMI).tz_localize(None).floor("s")
    t = guncelle(eski, set(config.hisse_evreni()), simdi, Yavas(),
                 TAHMIN_ONCESI_SINIR if arg.tahmin_oncesi else METIN_SINIRI, son_kontrol())
    log.info("KAP: %d satır (%d yeni) · %s", len(t), int((t["ilk_gorulme"] == simdi).sum()), t["durum"].value_counts().to_dict())
    if arg.kaydet:
        cache.yaz(t, DOSYA, KLASOR)
        cache.yaz(pd.DataFrame({"zaman": [simdi]}), "kontrol", KLASOR)
        if bulutlu:
            bulut.yukle(klasorler=[KLASOR])


if __name__ == "__main__":
    main()
