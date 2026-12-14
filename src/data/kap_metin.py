"""KAP bildirim HTML'ini düz metne çevirir; finansal raporlardan net kâr özet satırı çıkarır."""

import re
from datetime import date

from bs4 import BeautifulSoup, NavigableString, Tag

IAS29_BASLANGIC = date(2023, 12, 31)

BLOK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "ul", "ol"}


def _hucre(td: Tag) -> str:
    return " ".join(td.get_text(" ", strip=True).replace("\xa0", " ").split())


def _tablo(tablo: Tag) -> list[str]:
    satirlar = []
    for tr in tablo.find_all("tr"):
        if tr.find_parent("table") is not tablo:
            continue  # iç içe tablo kendi sırasında işlenir
        hucreler = [h for h in (_hucre(td) for td in tr.find_all(["td", "th"], recursive=False)) if h]
        if not hucreler:
            continue
        if len(hucreler) == 1:
            satirlar.append(hucreler[0])
        elif len(hucreler) == 2:
            satirlar.append(f"{hucreler[0]}: {hucreler[1]}")
        else:
            satirlar.append(" | ".join(hucreler))
    return satirlar


def _gurultu(satir: str) -> bool:
    """Bilgi taşımayan satırlar: boş liste/yer tutucu değerler, değeri boş ya da '-' olan alanlar."""
    if "[]" in satir or re.search(r"\[[A-Z_]{4,}\]", satir):
        return True
    if satir.endswith(": -") or satir.endswith(":") or satir in {"-", "Türkçe", "Turkish"}:
        return True
    return False


def html_metin(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    for t in soup(["script", "style", "noscript", "img", "svg", "button", "input"]):
        t.decompose()
    # KAP'ın XBRL (taksonomi) tabloları: İngilizce kopyaları, teknik alan adlarını ve boş hücreleri at,
    # alan başlığını (iç içe tablo) tek Türkçe metne indir.
    for t in soup.select(".content-en, .taxonomy-field-name-cell, .taxonomy-field-name, "
                         ".taxonomy-field-documentation, .financial-header-title, .report-lang-header, "
                         ".taxonomy-table-black-cell, .taxonomy-dimensional-context-cell"):
        t.decompose()
    for td in soup.select(".taxonomy-field-title"):
        etiket = " ".join(td.get_text(" ", strip=True).split())
        td.clear()
        td.append(etiket)
    # En dıştaki tabloları okunabilir satırlarla değiştir
    for tablo in soup.find_all("table"):
        if tablo.find_parent("table") is None:
            tablo.replace_with(NavigableString("\n" + "\n".join(_tablo(tablo)) + "\n"))
    for t in soup.find_all(BLOK):
        t.insert_before("\n")
        t.insert_after("\n")
    metin = soup.get_text("")
    metin = metin.replace("\xa0", " ")
    metin = re.sub(r"\s*\((Yes|No)\)", "", metin)
    satirlar = [" ".join(s.split()) for s in metin.splitlines()]
    satirlar = [s for s in satirlar if s and not _gurultu(s)]
    # Her ÖDA bildiriminin sonundaki standart sorumluluk beyanı (duygu taşımaz)
    satirlar = [s for s in satirlar if not s.startswith("Yukarıdaki açıklamalarımızın")]
    # Art arda tekrar eden satırları at (KAP sayfaları bazı başlıkları iki kez basar)
    temiz = [s for i, s in enumerate(satirlar) if i == 0 or s != satirlar[i - 1]]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(temiz)).strip()


def kisalt(metin: str, sinir: int = 1500) -> str:
    return metin if len(metin) <= sinir else metin[:sinir].rstrip() + " [...]"


# --------------------------------------------------------------------------- form alanları
_ETIKETLER = {"Özet Bilgi", "Bildirim İçeriği", "Açıklamalar", "Ek Açıklamalar", "Konsolide", "Konsolide Olmayan"}
_FORM = [
    r"Yapılan Açıklama Güncelleme mi ?\?:? ?(Evet|Hayır)",
    r"Yapılan Açıklama Düzeltme mi ?\?:? ?(Evet|Hayır)",
    r"Yapılan Açıklama Ertelenmiş Bir Açıklama mı ?\?:? ?(Evet|Hayır)",
    r"Konuya İlişkin Daha Önce Yapılan Açıklama(nın)? Tarihi:? ?(\d{2}[./]\d{2}[./]\d{4}|-)?",
]


def _benzer(a: str, b: str) -> bool:
    from difflib import SequenceMatcher
    a, b = a.lower().strip(" ."), b.lower().strip(" .")
    if not a or not b:
        return False
    parcalar = [p.strip() for p in a.split("/") if p.strip()]
    # Sadece başlığın kendisi ya da parçası olan kısa satırlar; başlık kelimeleri geçen içerik satırları değil
    if ":" in a or len(a) > 1.3 * len(b):
        return False
    return a in b or all(p in b for p in parcalar) or SequenceMatcher(None, a, b).ratio() > 0.8


def form_alanlarini_at(metin: str, baslik: str) -> str:
    """Bildirim formunun sabit alanlarını (güncelleme/düzeltme/ertelenmiş bayrakları, önceki açıklama
    tarihi, 'Özet Bilgi' gibi bölüm etiketleri) ve başlığın tekrarı olan tür satırını atar.
    Geriye: özet başlık + asıl içerik."""
    cikis = []
    for satir in metin.splitlines():
        if satir.startswith("Özet Bilgi "):          # düz (tablosuz) biçimde etiket satırın başında
            satir = satir[len("Özet Bilgi "):]
        for desen in _FORM:
            satir = re.sub(desen, "", satir)
        satir = " ".join(satir.split()).strip(" /")
        if not satir or satir in _ETIKETLER:
            continue
        # Başlığın (bildirim türü) tekrarı olan bölüm başlığı: ilk satır (özet başlık) hariç, en baştaki satırlarda
        if cikis and len(cikis) < 4 and _benzer(satir, baslik):
            continue
        cikis.append(satir)
    return "\n".join(cikis)


def _sayi(metin: str) -> float | None:
    t = metin.strip().replace(".", "").replace(",", ".")
    if t.startswith("(") and t.endswith(")"):
        t = "-" + t[1:-1]
    try:
        return float(t)
    except ValueError:
        return None


def _satir_bul(soup, etiket: str):
    for tr in soup.find_all("tr"):
        ilk = tr.find("td", recursive=False)
        if ilk and ilk.get_text("", strip=True).split("|")[0] == etiket:
            degerler = [td.get_text("", strip=True) for td in tr.find_all("td", recursive=False)
                        if "taxonomy-context-value" in (td.get("class") or [])]
            return tr, [_sayi(d) for d in degerler]
    return None, []


def _donem(tr) -> tuple[str | None, str | None]:
    """Satırın üstündeki en yakın sütun başlığından cari ve önceki dönem aralığı."""
    for onceki in tr.find_all_previous("tr"):
        t = " ".join(onceki.get_text(" ", strip=True).split())
        m = re.findall(r"(?:Cari|Önceki) Dönem (\d{2}\.\d{2}\.\d{4} - \d{2}\.\d{2}\.\d{4})", t)
        if len(m) >= 2:
            return m[0], m[1]
    return None, None


def ozet_cikar(html: str) -> dict | None:
    soup = BeautifulSoup(html, "lxml")
    banka = _satir_bul(soup, "kap-fr_InterestIncome")[0] is not None and _satir_bul(soup, "ifrs-full_Revenue")[0] is None
    tr, kar = _satir_bul(soup, "ifrs-full_ProfitLossAttributableToOwnersOfParent")
    kalem = "ana ortaklık"
    if tr is None or len(kar) < 2:
        tr, kar = _satir_bul(soup, "ifrs-full_ProfitLoss")
        kalem = "dönem kârı"
    if tr is None or len(kar) < 2:
        return None
    gtr, gelir = _satir_bul(soup, "kap-fr_InterestIncome" if banka else "ifrs-full_Revenue")
    cari, onceki = _donem(tr)
    birim_m = re.search(r"Sunum Para Birimi\s*(1\.000 TL|TL|USD|EUR|1\.000 USD)", soup.get_text(" "))
    carpan = 1000 if birim_m and birim_m.group(1).startswith("1.000") else 1
    return {
        "banka": banka, "kalem": kalem, "donem": cari, "onceki_donem": onceki,
        "birim": birim_m.group(1) if birim_m else "?",
        "kar_cari": kar[0] * carpan if kar[0] is not None else None,
        "kar_onceki": kar[1] * carpan if kar[1] is not None else None,
        "gelir_adi": "faiz gelirleri" if banka else "hasılat",
        "gelir_cari": gelir[0] * carpan if len(gelir) > 0 and gelir[0] is not None else None,
        "gelir_onceki": gelir[1] * carpan if len(gelir) > 1 and gelir[1] is not None else None,
    }


def degisim(cari, onceki) -> float | None:
    if cari is None or onceki in (None, 0):
        return None
    return (cari - onceki) / abs(onceki)


def tl(x: float | None) -> str:
    if x is None:
        return "-"
    for bolen, ad in [(1e9, "milyar"), (1e6, "milyon"), (1e3, "bin")]:
        if abs(x) >= bolen:
            return f"{x / bolen:,.2f} {ad} TL".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{x:,.0f} TL"


def yuzde(x):
    return f"%{abs(x) * 100:.0f}".replace(".", ",")


def kar_cumlesi(c, o):
    if c >= 0 and o < 0: return "zarardan kâra geçti"
    if c < 0 and o >= 0: return "kârdan zarara geçti"
    d = degisim(c, o)
    if c < 0:  # iki dönem de zarar
        return f"zarar {yuzde(d)} {'arttı' if c < o else 'azaldı'}"
    return f"net kâr {yuzde(d)} {'arttı' if d >= 0 else 'azaldı'}"


def ozet_satiri(o):
    gun, ay, yil = o["donem"].split(" - ")[1].split(".")
    bitis = date(int(yil), int(ay), int(gun))
    if bitis < IAS29_BASLANGIC:
        raise ValueError("Aralık 2023 öncesi dönem desteklenmiyor (canlı akışta görülmez)")
    else:
        not_ = "enflasyon muhasebesine göre"
    s = (f"Finansal özet ({o['donem']}): ana ortaklık payı net dönem kârı {tl(o['kar_cari'])}, "
         f"önceki yıl aynı dönem {tl(o['kar_onceki'])}; {kar_cumlesi(o['kar_cari'], o['kar_onceki'])} ({not_}).")
    if o["gelir_cari"] is not None and o["gelir_onceki"]:
        g = degisim(o["gelir_cari"], o["gelir_onceki"])
        ad = "Faiz gelirleri" if o["banka"] else "Hasılat"
        s += f" {ad} {tl(o['gelir_cari'])} (önceki yıl aynı dönem {tl(o['gelir_onceki'])}, {'+' if g >= 0 else '−'}{yuzde(g)})."
    return s
