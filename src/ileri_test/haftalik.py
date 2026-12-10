"""Haftalık isabet kaydı: her hafta sonunda ileri testin o ana kadarki doğruluk oranı bir satır olarak eklenir.

Dosya sadece sona ekleme ile büyür (ileri_test/haftalik_isabet.csv); geçmiş satırlar değiştirilmez.
Böylece isabetin haftadan haftaya nasıl değiştiği o tarihte görüldüğü hâliyle saklanır.
Hafta, verideki son işlem gününün haftasıdır; o haftanın cuma kapanışı geldiyse ya da hafta bittiyse kaydedilir.
"""

import logging
from pathlib import Path

import pandas as pd

from src import config
from src.ileri_test import kayit, sonuc as sonuc_mod

log = logging.getLogger("ileri_test")
DOSYA = kayit.IT_DIZINI / "haftalik_isabet.csv"


def oku(yol: Path = DOSYA) -> pd.DataFrame:
    return pd.read_csv(yol, dtype={"hafta": str}) if yol.exists() else pd.DataFrame()


def _hafta_adi(gun: pd.Timestamp) -> str:
    yil, hafta, _ = gun.isocalendar()
    return f"{yil}-H{hafta:02d}"


def satir_hesapla(sonuc: pd.DataFrame, son_gun: pd.Timestamp, simdi: pd.Timestamp) -> dict:
    """O ana kadar tamamlanan tüm tahminlerin ve sadece bu hafta tamamlananların isabeti."""
    t = sonuc[sonuc["durum"] == "tamamlandı"]
    hafta_basi = son_gun.normalize() - pd.Timedelta(days=son_gun.dayofweek)
    bu_hafta = t[pd.to_datetime(t["cikis_tarihi"]) >= hafta_basi]
    guclu = t[t["sinyal"] == "güçlü al"]

    def oran(pay, payda):
        return round(pay / payda, 4) if payda else None

    return {
        "hafta": _hafta_adi(son_gun),
        "kayit_zamani": simdi.strftime("%Y-%m-%d %H:%M"),
        "veri_son_gun": son_gun.strftime("%Y-%m-%d"),
        "tahmin_gunu": int(sonuc["tahmin_tarihi"].nunique()),
        "tamamlanan_tahmin": len(t),
        "tutan_tahmin": int(t["model_dogru"].sum()),
        "isabet": oran(t["model_dogru"].sum(), len(t)),
        "bu_hafta_tamamlanan": len(bu_hafta),
        "bu_hafta_tutan": int(bu_hafta["model_dogru"].sum()),
        "bu_hafta_isabet": oran(bu_hafta["model_dogru"].sum(), len(bu_hafta)),
        "hep_yukselir_isabeti": oran(t["gercek_yon"].sum(), len(t)),
        "guclu_al_sayisi": len(guclu),
        "guclu_al_tutan": int(guclu["gercek_yon"].sum()),
        "guclu_al_isabeti": oran(guclu["gercek_yon"].sum(), len(guclu)),
        "ort_5g_getiri": round(float(t["gerceklesen_getiri"].mean()), 4) if len(t) else None,
        "beklenen_isabet": sonuc_mod.BEKLENTI["model_isabeti"],
    }


def kaydet(veri: dict[str, pd.DataFrame], simdi: pd.Timestamp | None = None, yol: Path = DOSYA) -> bool:
    """Haftanın kaydı zamanı geldiyse ve henüz yoksa bir satır ekler. Dönüş: eklendi mi."""
    simdi = simdi or pd.Timestamp.now(tz=config.SAAT_DILIMI)
    if not veri:
        return False
    son_gun = max(df.index[-1] for df in veri.values())
    cuma = son_gun.normalize() + pd.Timedelta(days=4 - son_gun.dayofweek)
    hafta_bitti = son_gun.dayofweek == 4 or simdi.tz_localize(None).normalize() > cuma
    if not hafta_bitti:
        return False
    eski = oku(yol)
    hafta = _hafta_adi(son_gun)
    if len(eski) and hafta in set(eski["hafta"]):
        return False
    tahminler = kayit.tum_tahminler()
    if tahminler.empty:
        return False
    satir = satir_hesapla(sonuc_mod.sonuclari_hesapla(tahminler, veri), son_gun, simdi)
    pd.concat([eski, pd.DataFrame([satir])], ignore_index=True).to_csv(yol, index=False)
    log.info("Haftalık isabet kaydedildi: %s · %s/%s tutan (%s)", hafta, satir["tutan_tahmin"],
             satir["tamamlanan_tahmin"], satir["isabet"])
    return True
