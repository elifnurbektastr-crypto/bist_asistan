"""KAP bildirimleri için kural tabanlı olumlu/olumsuz/nötr etiketi (v3 kural katmanı, dondurulmuş; mantığı değiştirmeyin).

Kurallar yalnız bildirimin kendi metnini okur. None = kural karar veremiyor.
"""

import re

# ------------------------------------------------------------------ kâr payı
PAY = re.compile(r"Pay Biçiminde Ödeme:?[ \t]*(Ödenecek|Ödenmeyecek)", re.I)
DAGITMAMA = re.compile(
    r"dağıtıl(ma(ma|ması|masına|yacak|yacağı))"
    r"|dağıtım(ı)? yapıl(ma(ma|ması|masına|yacak|yacağı))"
    r"|dağıtım(ı)? (yapılamayacağı|yapılamayacak|gerçekleştirilemeyeceği|gerçekleştirilemeyecek)"
    r"|dağıtılabilir (net )?(dönem )?k[aâ]r(ı)? (oluşmadığından|oluşmaması|bulunmadığından|bulunmaması)", re.I)


# ------------------------------------------------------------------ ihale
SONUC = re.compile(r"İhale Sonucu:?[ \t]*([^\n]*)")
ALAN_ETIKETI = re.compile(r"^(İhale Konusu|İhaleyi Açan|İhaleye Teklif|İhalenin Sonuçlandığı|İhale Bedeli)")
IHALE_OLUMSUZ = re.compile(
    r"ikinci|üçüncü|dışındaki|başka bir (katılımcı|firma|şirket)|diğer bir (katılımcı|firma)"
    r"|kazanan.{0,40}arasında (bulunmamaktadır|yer almamaktadır)"
    r"|kazan(ıl)?ama|kazanamadı|lehimize sonuçlanma|kabul edilmeme|değerlendirme dışı|elen", re.I)
IHALE_OLUMLU = re.compile(
    r"kazan(ıl)?(dı|mıştır|ılmıştır|dığı)|uhde(miz|si)|1\. ?(sıra|ol)|birinci (sıra|ol)"
    r"|en (iyi|yüksek|avantajlı|düşük) teklif.{0,60}(şirketimiz|vererek|sunarak|bağlı ortaklığımız|iştirakimiz)"
    r"|sözleşme imzalan", re.I)


def ihale(metin):
    m = SONUC.search(metin)
    if not m:
        return None
    deger = m.group(1).strip()
    if not deger or ALAN_ETIKETI.match(deger):
        return None
    if IHALE_OLUMSUZ.search(deger):
        return "olumsuz", "ihale: kaybedildi", deger[:100]
    if IHALE_OLUMLU.search(deger):
        return "olumlu", "ihale: kazanıldı", deger[:100]
    return None   # süreç devam ediyor / belirsiz


# ------------------------------------------------------------------ finansal rapor (özet satırı)
OZET = re.compile(r"^Finansal özet \((?P<donem>[^)]*)\):.*?; (?P<cumle>[^(]*?) \((?P<not>nominal; dönem yıllık TÜFE ~%(?P<tufe>\d+)|enflasyon muhasebesine göre)\)", re.M)
DEGISIM = re.compile(r"(net kâr|zarar) %(\d+) (arttı|azaldı)")
REEL_BANT = 0.05   # nominal raporlarda reel değişim ±%5 içindeyse "TÜFE'ye yakın" → nötr


def finansal_rapor(metin):
    m = OZET.search(metin)
    if not m:
        return None
    cumle, nominal = m.group("cumle"), m.group("tufe") is not None
    if "zarardan kâra geçti" in cumle:
        return "olumlu", "FR: zarardan kâra", cumle
    if "kârdan zarara geçti" in cumle:
        return "olumsuz", "FR: kârdan zarara", cumle
    d = DEGISIM.search(cumle)
    if not d:
        return None
    kalem, oran, yon = d.group(1), int(d.group(2)) / 100, d.group(3)
    if kalem == "zarar":
        return ("olumsuz", "FR: zarar büyüdü", cumle) if yon == "arttı" else None   # azalan zarar: kural yok → model
    if yon == "azaldı":
        return "olumsuz", "FR: net kâr düştü", cumle
    if not nominal:
        return "olumlu", "FR: reel net kâr arttı", cumle
    tufe = int(m.group("tufe")) / 100
    reel = (1 + oran) / (1 + tufe) - 1
    if reel >= REEL_BANT:
        return "olumlu", "FR: nominal artış TÜFE'nin belirgin üstünde", f"{cumle}; reel {reel:+.0%}"
    if reel <= -REEL_BANT:
        return "olumsuz", "FR: nominal artış TÜFE'nin altında", f"{cumle}; reel {reel:+.0%}"
    return "nötr", "FR: nominal artış TÜFE'ye yakın", f"{cumle}; reel {reel:+.0%}"


def sermaye(metin):
    """Deneme 2: bedelsiz → olumlu; yalnız bedelli (tahsisli dahil) → nötr; ikisi birden ya da hiçbiri → model."""
    bedelsiz = "Bedelsiz Sermaye Artırımı" in metin
    bedelli = "Bedelli Sermaye Artırımı" in metin
    if bedelsiz and not bedelli:
        return ("olumlu", "sermaye: bedelsiz artırım", "formda 'Bedelsiz Sermaye Artırımı'")
    if bedelli and not bedelsiz:
        return ("nötr", "sermaye: bedelli artırım", "formda 'Bedelli Sermaye Artırımı' (fonlama ile sulanma dengede)")
    return None


# ------------------------------------------------------------------ a) kâr payı
NAKIT = re.compile(r"Nakit Kar Payı Ödeme Şekli:?[ \t]*(Peşin|Taksitli|\d+ ?Taksit|Ödenmeyecek)", re.I)


def kar_payi(metin):
    n, p = NAKIT.search(metin), PAY.search(metin)
    n = n.group(1).lower() if n else None
    p = p.group(1).lower() if p else None
    if (n and n != "ödenmeyecek") or p == "ödenecek":
        return "olumlu", "kâr payı: ödeme var", f"nakit={n}, pay={p}"
    if n == "ödenmeyecek" and p == "ödenmeyecek":
        return "olumsuz", "kâr payı: ödeme yok", "nakit ve pay biçimi ödemesi ödenmeyecek"
    m = DAGITMAMA.search(metin)
    return ("olumsuz", "kâr payı: dağıtmama ifadesi", m.group(0)) if m else None


# ------------------------------------------------------------------ b) kredi notu
def sade(s):
    s = s.replace("İ", "i").replace("I", "ı").lower()
    s = re.sub(r"[“”\"'‘’´`?]", " ", s)            # KAP'ta kesme işareti yerine '?' de geçiyor
    s = re.sub(r"\(\s*(?:trk?|tur|tr)\s*\)|\btrk?\b", " ", s)
    s = re.sub(r"[^\S\n]+", " ", s)
    s = re.sub(r"\b(b|ba|baa|caa|aa?) ([123])\b", r"\1\2", s)          # "B 2" → "b2"
    return re.sub(r"\b(a{1,3}|b{1,3}|c{1,3}) ([+-])(?=\s)", r"\1\2", s)      # "AA - (tr)" → "aa-"


# Ortak merdiven: 1 = en iyi. Ölçekler yalnız kendi içinde karşılaştırılır.
_SP = ["aaa", "aa+", "aa", "aa-", "a+", "a", "a-", "bbb+", "bbb", "bbb-", "bb+", "bb", "bb-", "b+", "b", "b-", "ccc+", "ccc", "ccc-", "cc", "c", "d"]
_MO = ["aaa", "aa1", "aa2", "aa3", "a1", "a2", "a3", "baa1", "baa2", "baa3", "ba1", "ba2", "ba3", "b1", "b2", "b3", "caa1", "caa2", "caa3", "ca", "c"]
_KV = ["j1+", "j1", "j2", "j3", "j4"]
_SIRA = [{n: i for i, n in enumerate(o)} for o in (_SP, _MO, _KV)]
NOT = r"(?:aaa|aa[123]|baa[123]|ba[123]|caa[123]|ca|a[123]|b[123]|aa[+-]?|a[+-]?|bbb[+-]?|bb[+-]?|b[+-]?|ccc[+-]?|cc|c|d|j[1-4]\+?)(?![\w+-])"
GOR = {"pozitif": 2, "olumlu": 2, "durağan": 1, "stabil": 1, "negatif": 0, "olumsuz": 0}
G = r"(pozitif|olumlu|durağan|stabil|negatif|olumsuz)"
DAN = r"\s?(?:seviyesinden|düzeyinden|notundan|görünümden|görünümünden|[dt][ae]n)\b"
GECIS_NOT = re.compile(rf"(?<![\w+-])({NOT}){DAN}((?:(?!seviyesine|düzeyine|\bnot[ua]|\bise\b)[^.;\n]){{0,90}}?)(?<![\w+-])({NOT})")
GECIS_OLAN = re.compile(rf"(?<![\w+-])({NOT})\s(?:olan|seviyesindeki|düzeyindeki)\b((?:(?!teyi[td]|\bise\b|görünüm)[^.;\n]){{0,90}}?)(?<![\w+-])({NOT})(?=\s?(?:y?[ae]\b|seviyesine|düzeyine|notuna|olarak (?:revize|güncel|değiş)))")
GECIS_GOR = re.compile(rf"\b{G}{DAN}([^.;\n]{{0,60}}?)\b{G}")
# Önceki görünüm yazmıyorsa: "görünümü negatif olarak revize / negatife çevirdi", "negatif izlemeye aldı". "Durağan olarak" yön belirtmez.
GOR_REVIZE = re.compile(r"görünüm\w*[^.;\n]{0,60}?\b(pozitif|negatif)(?:\s?[ea]\b|\s(?:olarak|yönde|yönlü))\s(?:revize|değiş|çevir|çevril|güncelle)\w*|\b(pozitif|negatif) izleme(?:ye|sine)? al\w*")
OLASI = re.compile(r"\bolası|ab[iı]lece|eb[iı]lece|beklen|risk")
ARTIS = re.compile(r"\b(?:yükselt\w*|yüksel(?:miş|di)\w*|artır(?:dı|ıl|mış)\w*|arttır(?:dı|ıl|mış)\w*|yukarı yönlü\w*|yukarı revize)")
DUSUS = re.compile(r"\b(?:düşür\w*|indir(?:di|il|miş|erek)\w*|aşağı yönlü\w*|aşağı revize)")
NOT_KELIME = re.compile(r"\bnot(?:u|un|unu|unun|lar|ları|larını|larının|umuz\w*)?\b")
GORUNUM = re.compile(r"görünüm")
# Cümle yalnız Türkiye'nin notunu anlatıyorsa atılır.
ULKE = re.compile(r"türkiye\s?(?:nin|cumhuriyeti\w*)?\s[^.]{0,60}?(?:not|görünüm|tavan)|ülke (?:notu(?:nu|nun)?\b|kredi|tavan)|hazine")
TEYIT = re.compile(r"\b(?:teyi[td]\w*|koru(?:n\w*|du|muş\w*|yan|yarak|mak)|sabit (?:bırak|tut)\w*|değişiklik (?:olma|yapılma)\w*|aynı seviyede)")
YAN_CUMLE = re.compile(r"\b(?:takiben|ardından|sonrasında|sonrası|akabinde|nedeniyle|paralel olarak|doğrultusunda|birlikte)\b")


def _yon(a, b):
    """İki not arası yön: +1 iyileşme, −1 kötüleşme, 0 aynı, None karşılaştırılamaz."""
    for s in _SIRA:
        if a in s and b in s:
            return (s[a] > s[b]) - (s[a] < s[b])
    return None


def sirket_parcalari(metin):
    """Cümleleri böler; Türkiye'nin notunu anlatan yan cümle ve cümleleri atar."""
    t = re.sub(r"\ba\.\s?ş\.?", " aş ", sade(metin))
    out = []
    for c in re.split(r"(?<![\d])\.\s+|;|\n", t):
        if ULKE.search(c):
            # "Türkiye'nin notunu ... takiben/ardından, <şirket cümlesi>": yalnız bağlaçtan sonrası şirkete ait
            m = None
            for m in YAN_CUMLE.finditer(c): pass
            kuyruk = c[m.end():] if m else ""
            if m and len(kuyruk) > 25 and not ULKE.search(kuyruk): out.append(kuyruk)
            continue
        out.append(c)
    return out


def kredi_notu(metin):
    """Öncelik: not değişikliği > görünüm değişikliği > teyit / yön yok."""
    p = sirket_parcalari(metin)
    yon, kanit = set(), ""
    for c in p:
        for m in [*GECIS_NOT.finditer(c), *GECIS_OLAN.finditer(c)]:
            y = _yon(m.group(1), m.group(3))
            if y: yon.add(y); kanit = kanit or m.group(0)[:80]
    if not yon:                                         # önceki→yeni not yazmıyorsa fiile bakılır
        for c in p:
            for desen, y in ((ARTIS, 1), (DUSUS, -1)):
                for m in desen.finditer(c):
                    once = c[max(0, m.start() - 120):m.start()]
                    n, g = [x.end() for x in NOT_KELIME.finditer(once)], [x.end() for x in GORUNUM.finditer(once)]
                    if OLASI.search(c[max(0, m.start() - 15):m.end() + 60]): continue
                    if n and (not g or n[-1] >= g[-1]): yon.add(y); kanit = kanit or c[max(0, m.start() - 60):m.end()]
    if len(yon) == 2: return None                       # çelişen not değişiklikleri → model
    if yon:
        return ("olumlu", "kredi: not artışı", kanit) if yon == {1} else ("olumsuz", "kredi: not düşüşü", kanit)
    for c in p:
        for m in GECIS_GOR.finditer(c):
            a, b = GOR[m.group(1)], GOR[m.group(3)]
            if a != b: yon.add(1 if b > a else -1); kanit = kanit or m.group(0)[:80]
    if not yon:
        for c in p:
            for m in GOR_REVIZE.finditer(c):
                yon.add(1 if (m.group(1) or m.group(2)) == "pozitif" else -1); kanit = kanit or m.group(0)[:80]
    if len(yon) == 2: return None
    if yon:
        return ("olumlu", "kredi: görünüm iyileşti", kanit) if yon == {1} else ("olumsuz", "kredi: görünüm kötüleşti", kanit)
    if any(TEYIT.search(c) for c in p): return "nötr", "kredi: teyit", ""
    return "nötr", "kredi: yön bilgisi yok", ""


def uygula(tur: str, tam_metin: str, kisa_metin: str):
    """(etiket, kural_adi, gerekce) ya da None. Kâr payı ve kredi notu tam metni, diğer kurallar özet satırı eklenmiş kısa metni okur."""
    if tur == "kâr payı": return kar_payi(tam_metin)
    if tur == "kredi derecelendirmesi": return kredi_notu(tam_metin)
    if tur == "ihale süreci/sonucu": return ihale(kisa_metin)
    if tur == "finansal rapor": return finansal_rapor(kisa_metin)
    if tur == "sermaye artırımı/azaltımı": return sermaye(kisa_metin)
    return None
