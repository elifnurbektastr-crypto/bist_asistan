"""EVDS verisini (TÜFE, fonlama faizi) bulut görevinde günde bir kez yeniler.

Kullanım:  python -m src.data.makro

Dosya zamanına bakılmaz: buluttan indirilen dosyanın zamanı bulutun son güncellemesidir ve gün içi
görev onu sürekli tazeler. Son başarılı yenilemenin günü ayrı bir işaret dosyasında tutulur.
Gelen tablo eksikse ya da geçmiş TÜFE değerleri değişmişse eski veri korunur.
"""

import logging
import sys

import numpy as np
import pandas as pd

from src import config
from src.data import cache, fetch

log = logging.getLogger("makro")
AD, KLASOR, ISARET = "evds", "makro", "evds_kontrol"


def sorun(eski: pd.DataFrame | None, yeni: pd.DataFrame) -> str:
    """Yeni tablo eskisinin yerine geçebilir mi? Boş metin: geçebilir."""
    for s in ("tufe", "politika_faizi"):
        if s not in yeni or yeni[s].dropna().empty:
            return f"{s} boş geldi"
        if eski is None:
            continue
        e, y = eski[s].dropna(), yeni[s].dropna()
        if len(e.index.difference(y.index)):
            return f"{s} serisinde eskiden olan tarihler eksik"
        if s == "tufe" and not np.allclose(e, y.reindex(e.index)):
            return "geçmiş TÜFE değerleri değişmiş"
    return ""


def yenile(simdi: pd.Timestamp | None = None) -> bool:
    """Bugün yenilenmediyse yeniler. Dönüş: veri bugün için güncel mi?"""
    bugun = (simdi or pd.Timestamp.now(tz=config.SAAT_DILIMI)).strftime("%Y-%m-%d")
    isaret = cache.oku(ISARET, KLASOR)
    if isaret is not None and isaret["gun"].iloc[-1] == bugun:
        log.info("EVDS verisi bugün zaten yenilendi.")
        return True
    eski, once = cache.oku(AD, KLASOR), cache.guncelleme_tarihi(AD, KLASOR)
    yeni = fetch.evds_verisi(yenile=True)
    if yeni is None or cache.guncelleme_tarihi(AD, KLASOR) == once:   # hata olunca eski tablo döner, dosya yazılmaz
        log.warning("EVDS verisi yenilenemedi; eski veri kullanılıyor.")
        return False
    if neden := sorun(eski, yeni):
        if eski is not None:
            cache.yaz(eski, AD, KLASOR)
        log.warning("EVDS verisi kabul edilmedi (%s); eski veri korundu.", neden)
        return False
    cache.yaz(pd.DataFrame({"gun": [bugun]}), ISARET, KLASOR)
    log.info("EVDS yenilendi: TÜFE %s, faiz %s tarihine kadar.", yeni["tufe"].last_valid_index().date(), yeni["politika_faizi"].last_valid_index().date())
    return True


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    sys.exit(0 if yenile() else 1)
