"""docs/akademik-rapor.md dosyasının günlük bakımı.

Metinde iki tür işaret vardır; GitHub'da görünmezler:
  <!--c:v1.dogruluk-->50,8<!--/-->     canlı test sayısı: her gün kayıtlardan yenilenir
  <!--g:v1.auc-->52,01<!--/-->         geçmiş test sayısı: DEĞİŞTİRİLMEZ, docs/akademik-ekler/gecmis-test.json ile karşılaştırılır
  <!-- CANLI:ad --> ... <!-- /CANLI:ad -->   her gün yeniden üretilen blok
Yöntem ve yorum metnine dokunulmaz; yalnız basit kurallarla karşılaştırma cümleleri (kural, as4) bloktur. Kayıtlarla uyuşmayan sayı ve kalan işler listelenir, mailde gösterilir.
"""

import json
import logging
import re
from pathlib import Path

import pandas as pd

from src import config
from src.ileri_test import akademik as a

log = logging.getLogger("ileri_test")
YOL = config.KOK_DIZIN / "docs" / "akademik-rapor.md"
GECMIS = config.KOK_DIZIN / "docs" / "akademik-ekler" / "gecmis-test.json"
ISARET = re.compile(r"<!--([cg]):([\w.]+?)(:en)?-->(.*?)<!--/-->", re.S)
BLOK = r"(<!-- CANLI:{0} -->\n)(.*?)(<!-- /CANLI:{0} -->)"


def _bicim(x, ondalik: int, en: bool) -> str:
    if x is None or pd.isna(x):
        return "n/a" if en else "yok"
    m = f"{x:,.{ondalik}f}"      # binlik ayırıcı: Türkçe 119.425, İngilizce 119,425
    return m if en else m.translate(str.maketrans(",.", ".,"))


def canli_sayilar(gun: pd.Timestamp, modeller: dict, o: dict) -> dict[str, tuple]:
    """{anahtar: (değer, ondalık)}; sonucu olmayan model için gün 0, ölçüler boş."""
    c = {"tarih": (f"{gun:%d.%m.%Y}", None), "tarih_en": (f"{gun:%Y-%m-%d}", None)}
    for ad in modeller:
        q = o.get(ad)
        ar = a.auc_araligi(q["auc_gunluk"]) if q else None
        c |= {f"{ad}.gun": (q["gun"] if q else 0, 0), f"{ad}.tahmin": (q["tahmin"] if q else 0, 0)}
        for k in ("dogruluk", "hep_yukselir", "hep_duser", "auc", "guclu_isabet"):
            c[f"{ad}.{k}"] = (100 * q[k] if q else None, 1)
        c |= {f"{ad}.auc_alt": (100 * ar[0] if ar else None, 1), f"{ad}.auc_ust": (100 * ar[1] if ar else None, 1)}
    return c


def gecmis_deger(j: dict, anahtar: str):
    """'v1.auc' → modeller.v1.auc; 'v1.auc_ga.0' → aralığın alt ucu; 'hep_yukselir' → genel alan."""
    p = anahtar.split(".")
    x = j["modeller"][p[0]] if p[0] in j["modeller"] else j[p[0]]
    for k in p[1:]:
        x = x[int(k)] if isinstance(x, list) else x[k]
    return x


def _gelisim(dizin: Path) -> list[str]:
    satir = [[f"{pd.Timestamp(f.stem):%d.%m.%Y}", m, f"[günlük](akademik-gunluk/{f.stem}.md)"]
             for f in sorted((dizin / "gelistirme").glob("*.md")) for m in re.findall(r"^### (.+)$", f.read_text(encoding="utf-8"), re.M)]
    return a.tablo(["Tarih", "Çalışma", "Ayrıntı"], satir) if satir else ["Henüz günlük kaydı yok.", ""]


def guncelle(gun: pd.Timestamp, modeller: dict, endeks: pd.DataFrame, yol: Path = YOL, gecmis: Path = GECMIS, dizin: Path = a.DIZIN) -> tuple[str, list[str], list[str]]:
    """(yeni metin, bugün değişenler, uyarı ve kalan işler). Dosyayı yazmaz."""
    metin = yol.read_text(encoding="utf-8")
    bolum5, o = a.birikimli(gun, modeller, endeks)
    sayilar, j = canli_sayilar(gun, modeller, o), json.loads(gecmis.read_text(encoding="utf-8"))
    degisen, uyari = {}, []

    def yenile(m: re.Match) -> str:
        tur, ad, en, eski = m[1], m[2], bool(m[3]), m[4]
        try:
            if tur == "c":
                d, ond = sayilar[ad]
                yeni = d if ond is None else _bicim(d, ond, en)
            else:
                d = gecmis_deger(j, ad)
                yeni = _bicim(d, len(re.split("[.,]", eski)[1]) if not isinstance(d, int) and re.search("[.,]", eski) else 0, en)
        except (KeyError, IndexError, TypeError, ValueError):
            uyari.append(f"UYUŞMAZLIK: metindeki '{ad}' sayısının kayıtlarda karşılığı bulunamadı")
            return m[0]
        if yeni == eski:
            return m[0]
        if tur == "g":
            uyari.append(f"UYUŞMAZLIK: geçmiş test sayısı '{ad}' metinde {eski}, kayıtta {yeni}")
            return m[0]
        degisen.setdefault(ad, f"Canlı sayı {ad}: {eski} → {yeni}")
        return f"<!--c:{ad}{m[3] or ''}-->{yeni}<!--/-->"

    metin = ISARET.sub(yenile, metin)
    bloklar = {"tablo": ("Tablo 5-6 (canlı test)", [x for x in bolum5[2:]]), "gelisim": ("5.7 Günlük gelişim kaydı", _gelisim(dizin)),
               "kural": ("6.2 basit kural karşılaştırması", [a.kural_cumlesi(gun, o)]), "as4": ("7. Tartışma, AS4 karşılaştırması", [a.as4_cumlesi(gun, o)])}
    for ad, (baslik, satirlar) in bloklar.items():
        desen = re.compile(BLOK.format(ad), re.S)
        m = desen.search(metin)
        if not m:
            uyari.append(f"UYUŞMAZLIK: raporda '{ad}' bloğu bulunamadı")
            continue
        yeni = "\n".join(satirlar).strip() + "\n"
        if yeni != m[2]:
            degisen[ad] = f"{baslik} yenilendi"
            metin = desen.sub(lambda x: x[1] + yeni + x[3], metin)
    return metin, list(degisen.values()), uyari


def cuma_isleri(gun: pd.Timestamp, modeller: dict, endeks: pd.DataFrame, metin: str, uyarilar: list[str], dizin: Path = a.DIZIN) -> list[str]:
    """Haftalık gözden geçirme listesi. Yorum metni kendiliğinden değişmez; nerenin okunması gerektiği söylenir."""
    _, o = a.birikimli(gun, modeller, endeks)
    c = list(uyarilar) + ["Tablo 5 ve 6 ile özetteki canlı sayılar kendiliğinden yenilendi; özet ve tartışma cümleleri bu sayılarla birlikte okunmalı"]
    for ad in a.sifir_noktasi(o)[1]:
        ar = a.auc_araligi(o[ad]["auc_gunluk"])
        c.append(f"7. Tartışma: {ad} için canlı AUC aralığı [{a.s(ar[0])}; {a.s(ar[1])}] 0,50 değerini içermiyor; canlı bulgu cümlesi gözden geçirilmeli")
    if a.deneme_basliklari(gun - pd.Timedelta(days=int(gun.dayofweek)), gun, dizin):
        c.append("5. Gelişim süreci ve Ek C: bu haftanın denemeleri özetlenmeli")
    c += [f"{metin.count(k)} yerde \"{k}\" var" for k in ("ELİFNUR DOLDURACAK", "DOĞRULANACAK") if k in metin]
    return c
