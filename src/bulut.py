"""Bulut köprüsü: yerelde üretilen veri dosyalarını Supabase Storage'a yükler / buluttan indirir.

Neden: Buluttaki uygulama Yahoo'ya bağlanmaz (bulut sunucuları sık engelleniyor). Veriyi her akşam
yerel bilgisayar günceller ve buraya yükler; buluttaki uygulama açılışta buradan indirir.
Sadece değişen dosyalar aktarılır: 'manifest.json' her dosyanın SHA-256 parmak izini tutar.

Kullanım:  python -m src.bulut --yukle     (yerel → bulut, secret anahtar gerekir)
           python -m src.bulut --indir     (bulut → yerel; uygulama bunu kendisi yapar)
"""

import argparse
import hashlib
import json
import logging
import os
import time
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

from src import config

log = logging.getLogger(__name__)
KOVA = "veri"
MANIFEST = "manifest.json"
DENEME, BEKLEME = 4, 5.0   # anlık ağ kopukluğunda (bağlantı sıfırlandı, zaman aşımı) yeniden deneme
# Uygulamanın okuduğu klasörler (ham Excel, admin veritabanı ve model dosyası buluta gitmez)
KLASORLER = ["fiyat", "makro", "model", "backtest", "temettu", "anlik", "kap", "kap_dm"]


def ayarlar() -> dict:
    """Supabase adresi ve anahtarları (.env yerelde; Streamlit Cloud'da 'Secrets' ortam değişkeni olur)."""
    load_dotenv(config.KOK_DIZIN / ".env")
    return {
        "url": os.getenv("SUPABASE_URL", "").strip(),
        "publishable": os.getenv("SUPABASE_PUBLISHABLE_KEY", "").strip(),
        "secret": os.getenv("SUPABASE_SECRET_KEY", "").strip(),
    }


def istemci(yazma: bool = False):
    """Supabase istemcisi. yazma=True ise secret anahtar şart (sadece yerel bilgisayarda)."""
    from supabase import create_client

    a = ayarlar()
    anahtar = a["secret"] if yazma else (a["secret"] or a["publishable"])
    if not a["url"] or not anahtar:
        raise RuntimeError("SUPABASE_URL ve " + ("SUPABASE_SECRET_KEY" if yazma else "bir Supabase anahtarı")
                           + " tanımlı değil.")
    return create_client(a["url"], anahtar)


def yerel_manifest(veri_dizini: Path = config.VERI_DIZINI, klasorler: list[str] | None = None) -> dict[str, str]:
    """Yüklenecek her dosyanın göreli yolu → SHA-256 parmak izi (klasorler verilirse sadece onlar)."""
    sonuc = {}
    for klasor in klasorler or KLASORLER:
        for yol in sorted((veri_dizini / klasor).glob("*.parquet")):
            sonuc[f"{klasor}/{yol.name}"] = hashlib.sha256(yol.read_bytes()).hexdigest()
    return sonuc


def alt_kume(manifest: dict[str, str], klasorler: list[str] | None) -> dict[str, str]:
    """Manifestten sadece verilen klasörlerin dosyaları."""
    if not klasorler:
        return dict(manifest)
    return {y: h for y, h in manifest.items() if y.split("/", 1)[0] in klasorler}


def farklar(kaynak: dict[str, str], hedef: dict[str, str]) -> tuple[list[str], list[str]]:
    """Kaynaktan hedefe aktarılması gereken (yeni/değişen) ve hedeften silinmesi gereken dosyalar."""
    aktar = sorted(y for y, h in kaynak.items() if hedef.get(y) != h)
    sil = sorted(y for y in hedef if y not in kaynak)
    return aktar, sil


def _yeniden_dene(is_, ad: str, deneme: int = DENEME, bekleme: float = BEKLEME, uyu=time.sleep):
    """Ağ katmanı hatalarında (httpx.TransportError) artan beklemeyle yeniden dener; başka hatayı hemen iletir.

    Supabase ile GitHub arasındaki bağlantı ara sıra 'Connection reset by peer' ile kopuyor;
    tek dosyadaki bu kopukluk bütün günlük görevi düşürmesin.
    """
    import httpx

    for k in range(deneme):
        try:
            return is_()
        except httpx.TransportError as hata:
            if k == deneme - 1:
                raise
            log.warning("%s: %s; %.0f sn sonra yeniden (%d/%d)", ad, type(hata).__name__, bekleme * (k + 1), k + 2, deneme)
            uyu(bekleme * (k + 1))


def _bulut_manifest(kova) -> dict[str, str]:
    try:
        return json.loads(_yeniden_dene(lambda: kova.download(MANIFEST), MANIFEST)).get("dosyalar", {})
    except Exception:   # ilk yükleme: manifest yok
        return {}


def yukle(veri_dizini: Path = config.VERI_DIZINI, klasorler: list[str] | None = None) -> int:
    """Değişen dosyaları buluta yükler; dönen değer yüklenen dosya sayısı.

    klasorler verilirse sadece onlar aktarılır; buluttaki diğer dosyaların kayıtları korunur
    (ör. canlı veri görevi 15 dakikada bir sadece 'anlik' klasörünü yükler).
    """
    kova = istemci(yazma=True).storage.from_(KOVA)
    bulut = _bulut_manifest(kova)
    yerel_kisim = yerel_manifest(veri_dizini, klasorler)
    aktar, sil = farklar(yerel_kisim, alt_kume(bulut, klasorler))
    yerel = {**{y: h for y, h in bulut.items() if y not in alt_kume(bulut, klasorler)}, **yerel_kisim}
    for yol in aktar:
        veri = (veri_dizini / yol).read_bytes()
        _yeniden_dene(lambda: kova.upload(yol, veri, {"content-type": "application/octet-stream", "upsert": "true"}), yol)
    if sil:
        kova.remove(sil)
    icerik = {"guncelleme": pd.Timestamp.now(tz=config.SAAT_DILIMI).isoformat(timespec="seconds"),
              "dosyalar": yerel}
    _yeniden_dene(lambda: kova.upload(MANIFEST, json.dumps(icerik, indent=1).encode(),
                                      {"content-type": "application/json", "upsert": "true"}), MANIFEST)
    log.info("Buluta yüklendi: %d dosya (%d silindi, %d değişmedi).", len(aktar), len(sil),
             len(yerel_kisim) - len(aktar))
    return len(aktar)


def indir(veri_dizini: Path = config.VERI_DIZINI, klasorler: list[str] | None = None) -> str | None:
    """Buluttaki değişen dosyaları indirir (klasorler verilirse sadece onlar). Dönen değer: son güncelleme."""
    kova = istemci().storage.from_(KOVA)
    icerik = json.loads(_yeniden_dene(lambda: kova.download(MANIFEST), MANIFEST))
    aktar, _ = farklar(alt_kume(icerik["dosyalar"], klasorler), yerel_manifest(veri_dizini, klasorler))
    # Dosyanın zamanı = verinin gerçekte güncellendiği an (indirme anı değil). Yoksa günlük görev
    # "bu dosyalar az önce yazıldı" sanıp Yahoo'dan yeni günü hiç istemez (önbellek tazelik kuralı).
    zaman = pd.Timestamp(icerik["guncelleme"]).timestamp() if icerik.get("guncelleme") else None
    for yol in aktar:
        hedef = veri_dizini / yol
        hedef.parent.mkdir(parents=True, exist_ok=True)
        veri = _yeniden_dene(lambda: kova.download(yol), yol)
        if hashlib.sha256(veri).hexdigest() != icerik["dosyalar"][yol]:
            raise RuntimeError(f"{yol} indirilirken bozuldu (parmak izi uyuşmuyor).")
        hedef.write_bytes(veri)
        if zaman:
            os.utime(hedef, (zaman, zaman))
    log.info("Buluttan indirildi: %d dosya.", len(aktar))
    return icerik.get("guncelleme")


def bulutta_mi() -> bool:
    """Uygulama Streamlit Cloud'da mı çalışıyor? (Secrets'ta ya da .env'de BIST_BULUT = "1")"""
    ayarlar()   # .env'i yükler (ortamda zaten olan değerleri ezmez)
    return os.getenv("BIST_BULUT") == "1"


def main() -> None:
    ayr = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ayr.add_mutually_exclusive_group(required=True)
    g.add_argument("--yukle", action="store_true")
    g.add_argument("--indir", action="store_true")
    arg = ayr.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        yukle() if arg.yukle else indir()
    except Exception as hata:
        if os.getenv("GITHUB_ACTIONS") == "true":
            # GitHub'da herkese açık 'annotation' olarak görünür (secret değerleri GitHub maskeler)
            print(f"::error::bulut {'yukle' if arg.yukle else 'indir'}: {type(hata).__name__}: {str(hata)[:300]}")
        raise


if __name__ == "__main__":
    main()
