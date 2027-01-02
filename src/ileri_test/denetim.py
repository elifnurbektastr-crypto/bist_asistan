"""Süre denetimi: kayıt süresi dolmuş bir işlem gününde eksik varsa GitHub işini kırmızı yapar.

Tek bir denemenin başarısız olması normaldir (yedek denemeler var). Ama süre dolduğunda tahmin ya da
açılış kaydı hâlâ yoksa o gün kalıcı olarak kaybedilmiştir; iş yeşil görünmemelidir.
Aynı eksik bir kez bildirilir (DAMGA dosyası), yoksa 15 dakikada bir kırmızı iş ve uyarı maili oluşurdu.

Tatiller: o gün için hiçbir kayıt yoksa endeks verisine bakılır. Veride sonraki bir gün varken o gün
yoksa tatildir. Veri henüz o güne ulaşmadıysa karar sonraki çalışmaya kalır; BELIRSIZ_SINIR hafta içi
günden uzun süren belirsizlik de hatadır (en uzun bayram tatili bu kadar sürmez).

  python -m src.ileri_test.denetim
"""

import json
import logging
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd

from src import config
from src.ileri_test import kayit, posta

log = logging.getLogger("ileri_test")
DAMGA = "denetim_son.json"
BASLANGIC = "2027-01-04"   # denetimin başladığı gün; önceki eksikler makalede ve günlükte yazılı
BELIRSIZ_SINIR = 6


def _gunler(dizin: Path, tur: str = "tahmin") -> set[str]:
    return set(kayit.zinciri_oku(dizin, tur)["tarih"])


def islem_gunleri(endeks: pd.DataFrame) -> pd.DatetimeIndex:
    """Endeksin işlem günleri. Hacmi sıfır olan son satır sayılmaz: Yahoo'nun sahte tatil satırı olabilir."""
    return endeks.index[:-1] if len(endeks) and endeks["hacim"].iloc[-1] == 0 else endeks.index


def damga_oku(kok: Path = kayit.IT_DIZINI) -> dict[str, str]:
    """{'tahmin': son bildirilen gün, 'acilis': ...}; dosya yoksa boş."""
    yol = kok / DAMGA
    return json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else {}


def eksikler(simdi: pd.Timestamp, endeks_gunleri: pd.DatetimeIndex, kok: Path = kayit.IT_DIZINI) -> tuple[list[str], dict[str, str]]:
    """Süresi dolmuş günlerin eksikleri ve bildirilince yazılacak damga."""
    modeller = {ad: _gunler(d) for ad, d in posta.modelleri_bul(kok).items()}
    acilislar = _gunler(kok, "acilis")
    endeks = {f"{g:%Y-%m-%d}" for g in endeks_gunleri}
    son_endeks = max(endeks, default="")
    eski = damga_oku(kok)
    yeni, sorunlar, belirsiz = dict(eski), [], []
    for gun in pd.bdate_range(BASLANGIC, simdi.tz_localize(None).normalize()):
        g = f"{gun:%Y-%m-%d}"
        kayit_var = g in acilislar or any(g in x for x in modeller.values())
        if not kayit_var and g not in endeks:
            sabit_tatil = (gun.month, gun.day) in posta.SABIT_TATIL
            if g > son_endeks and not sabit_tatil and simdi > kayit.son_gecerli_zaman(gun):
                belirsiz.append(g)
            continue   # tatil ya da henüz bilinmiyor
        if simdi > kayit.son_gecerli_zaman(gun, "acilis") and g > eski.get("acilis", "") and g not in acilislar:
            sorunlar.append(f"{g}: açılış fiyatları kaydedilmedi, süresi doldu")
            yeni["acilis"] = g
        if simdi > kayit.son_gecerli_zaman(gun) and g > eski.get("tahmin", ""):
            yok = [ad for ad, x in modeller.items() if g not in x and x and g > min(x)]
            if yok:
                sorunlar.append(f"{g}: tahmin yok, süresi doldu ({', '.join(yok)})")
                yeni["tahmin"] = g
            if (kok / posta.DAMGA).exists() and (kok / posta.DAMGA).read_text(encoding="utf-8").strip() < g:
                sorunlar.append(f"{g}: durum maili gönderilemedi")
                yeni["tahmin"] = g
    if len(belirsiz) > BELIRSIZ_SINIR and belirsiz[-1] > eski.get("belirsiz", ""):
        sorunlar.append(f"{belirsiz[0]} tarihinden beri ne kayıt ne fiyat verisi var; veri kaynağını kontrol et")
        yeni["belirsiz"] = belirsiz[-1]
    return sorunlar, yeni


def _damgala(damga: dict[str, str], kok: Path = kayit.IT_DIZINI) -> None:
    yol = kok / DAMGA
    yol.write_text(json.dumps(damga, indent=1) + "\n", encoding="utf-8", newline="\n")
    if os.getenv("GITHUB_ACTIONS") != "true":
        return
    for k in (["add", "--", str(yol)], ["commit", "-m", "İleri test: eksik gün bildirildi", "--", str(yol)],
              ["pull", "--rebase", "--autostash", "origin", "main"], ["push", "origin", "HEAD"]):
        s = subprocess.run(["git", *k], cwd=config.KOK_DIZIN, capture_output=True, text=True, encoding="utf-8", timeout=180)
        if s.returncode:   # damga gitmezse sonraki çalışma yeniden kırmızı olur: güvenli taraf
            log.warning("Denetim damgası gönderilemedi (git %s): %s", k[0], (s.stdout + s.stderr).strip()[:200])
            return


def main() -> int:
    from src.data import cache
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    endeks = cache.oku(config.ENDEKS)
    if endeks is None:
        print("::error::Süre denetimi yapılamadı: endeks verisi yok.")
        return 1
    sorunlar, damga = eksikler(pd.Timestamp.now(tz=config.SAAT_DILIMI), islem_gunleri(endeks))
    if not sorunlar:
        print("✓ Süresi dolmuş günlerde yeni eksik yok.")
        return 0
    for s in sorunlar:
        print(f"::error::{s}")
    _damgala(damga)
    return 1


if __name__ == "__main__":
    sys.exit(main())
