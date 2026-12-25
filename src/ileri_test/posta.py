"""Günlük durum maili: her modelin bugünkü kaydı, isabeti ve varsa sorunlar.

Günde bir kez gider: bütün modeller o günü kaydedince hemen, eksik varsa en geç 22:00'den sonraki ilk çalışmada.
Modeller klasörden bulunur (ileri_test altında zincir.csv olan her dizin); yeni eklenen model kendiliğinden rapora girer.
Ayarlar: MAIL_ADRES (gönderen ve alan) ve MAIL_SIFRE (Gmail uygulama şifresi). Yoksa mail atlanır.

  python -m src.ileri_test.posta            # sırası geldiyse gönder
  python -m src.ileri_test.posta --goster   # göndermeden ekrana yaz
"""

import argparse
import html
import json
import logging
import os
import smtplib
import subprocess
from email.message import EmailMessage
from pathlib import Path

import numpy as np
import pandas as pd

from src import config
from src.ileri_test import kayit, sonuc
from src.ileri_test.karsilastirma import gunluk_auc

log = logging.getLogger("ileri_test")
SON_SAAT = 22            # eksik kayıt varsa bu saate kadar beklenir
SON_GUN = 10             # "son dönem" penceresi: sonucu belli olan son 10 tahmin günü
ZAYIF_SIRALAMA = 0.47    # son 10 günün ortalaması bunun altındaysa uyarı (0,50 = yazı tura)
DAMGA = "posta_son.txt"  # son mailin günü; aynı gün ikinci mail gitmesin


def modelleri_bul(kok: Path = kayit.IT_DIZINI) -> dict[str, Path]:
    """{ad: dizin}. Kök dizin v1'dir; diğerlerinin adı klasör yoludur (ör. 'v2', 'haftalik/v3')."""
    d = {("v1" if y.parent == kok else y.parent.relative_to(kok).as_posix()): y.parent for y in kok.rglob("zincir.csv")}
    return dict(sorted(d.items(), key=lambda x: (x[0].count("/"), x[0])))


def rapor_gunu(simdi: pd.Timestamp) -> pd.Timestamp:
    """Akşam 18'den sonra bugün, öncesinde bir önceki hafta içi günü (gece ve sabah yedekleri dünü tamamlar)."""
    gun = simdi.tz_localize(None).normalize()
    if simdi.hour < 18:
        gun -= pd.Timedelta(days=1)
    return gun if gun.dayofweek < 5 else gun - pd.offsets.BDay(1)


def model_durumu(dizin: Path, gun: pd.Timestamp, veri: dict[str, pd.DataFrame]) -> dict:
    """Tek modelin özeti ve sorunları."""
    t = kayit.tum_tahminler(dizin)
    s = sonuc.sonuclari_hesapla(t, veri)
    b = t[t["tahmin_tarihi"] == gun]
    tamam = s.groupby("tahmin_tarihi")["durum"].agg(lambda x: (x == "tamamlandı").mean() >= 0.9)
    gunler = list(tamam.index[tamam])
    c = s[s["tahmin_tarihi"].isin(gunler) & s["model_dogru"].notna()]
    son = c[c["tahmin_tarihi"].isin(gunler[-SON_GUN:])]
    guclu = c[c["sinyal"] == "güçlü al"]
    siralama = np.nanmean([gunluk_auc(x) for _, x in son.groupby("tahmin_tarihi")]) if len(son) else np.nan
    sorun = [f"kayıt bozuk: {x}" for x in kayit.dogrula(dizin)]
    if b.empty:
        sorun.append(f"{gun:%d.%m} tahmini YOK (son kayıt {t['tahmin_tarihi'].max():%d.%m})")
    else:
        if len(b) < 90:
            sorun.append(f"yalnız {len(b)} hisse tahmin edildi")
        if b["yukselis_olasiligi"].isna().any() or b["yukselis_olasiligi"].std() < 0.005:
            sorun.append("tahminler boş ya da hepsi neredeyse aynı")
    if len(gunler) >= SON_GUN and siralama < ZAYIF_SIRALAMA:
        sorun.append(f"son {SON_GUN} günde hisseleri sıralama gücü zayıf ({siralama:.2f}; 0,50 yazı tura)")
    surum = dizin / "model_surumu.json"
    egitim = json.loads(surum.read_text(encoding="utf-8")).get("egitim_son_tarih") if surum.exists() else None
    return {"bugun": len(b), "guclu_bugun": int((b["sinyal"] == "güçlü al").sum()) if len(b) else 0, "gun": len(gunler),
            "isabet": c["model_dogru"].mean(), "hep_yukselir": c["gercek_yon"].mean(), "son_isabet": son["model_dogru"].mean(),
            "siralama": siralama, "guclu": len(guclu), "guclu_isabet": guclu["gercek_yon"].mean(), "egitim": egitim, "sorun": sorun}


def durum_topla(gun: pd.Timestamp, veri: dict, kok: Path = kayit.IT_DIZINI) -> tuple[dict[str, dict], list[str]]:
    modeller, sorunlar = {}, []
    for ad, dizin in modelleri_bul(kok).items():
        try:
            modeller[ad] = model_durumu(dizin, gun, veri)
            sorunlar += [f"{ad}: {x}" for x in modeller[ad]["sorun"]]
        except Exception as hata:   # bir modelin okunamaması maili durdurmaz, sorun olarak yazılır
            log.exception("%s durumu okunamadı", ad)
            sorunlar.append(f"{ad}: durumu okunamadı ({type(hata).__name__})")
    acilis = (kok / "acilislar" / f"{gun:%Y-%m-%d}.csv").exists()
    if not acilis:
        sorunlar.append(f"{gun:%d.%m} açılış fiyatları kaydedilmedi")
    if modeller and not acilis and all(m["bugun"] == 0 for m in modeller.values()):
        sorunlar = [f"{gun:%d.%m} için hiç kayıt yok. Borsa tatilse normal; değilse GitHub Actions'a bak.",
                    *(x for x in sorunlar if "YOK" not in x and "açılış" not in x)]
    return modeller, sorunlar


def _y(x) -> str:
    return "–" if x is None or pd.isna(x) else f"%{100 * x:.1f}".replace(".", ",")


def icerik(gun: pd.Timestamp, modeller: dict[str, dict], sorunlar: list[str]) -> tuple[str, str, str]:
    """(konu, düz metin, html)"""
    konu = f"BIST asistan {gun:%d.%m.%Y}: " + (f"{len(sorunlar)} sorun var" if sorunlar else "sorun yok")
    bas = ["Model", "Bugün", "Güçlü al", "Biten gün", "İsabet", "Hep yükselir", f"Son {SON_GUN} gün", "Güçlü al isabeti", "Eğitim sonu"]
    satir = [[ad, f"{m['bugun']} hisse" if m["bugun"] else "YOK", str(m["guclu_bugun"]), str(m["gun"]), _y(m["isabet"]), _y(m["hep_yukselir"]),
              _y(m["son_isabet"]), f"{_y(m['guclu_isabet'])} ({m['guclu']})", m["egitim"] or "–"] for ad, m in modeller.items()]
    not_ = ("İsabet, sonucu belli olan tahminlerin doğru çıkma oranıdır; yanındaki 'hep yükselir' ile birlikte okunmalı. "
            "Modellerin biten gün sayısı farklıysa isabetleri doğrudan karşılaştırılamaz. Yatırım tavsiyesi değildir.")
    liste = sorunlar or ["Bütün modeller bugünü kaydetti, kayıtlar sağlam."]
    metin = "\n".join([konu, "", *(f"- {x}" for x in liste), "", " | ".join(bas), *(" | ".join(r) for r in satir), "", not_])
    h = html.escape
    huc = 'style="padding:6px 10px;border-bottom:1px solid #ddd;text-align:left"'
    renk = "#b3261e" if sorunlar else "#1b6e3c"
    govde = (f'<div style="font-family:Arial,sans-serif;font-size:14px;color:#222"><h2 style="font-size:18px;color:{renk}">{h(konu)}</h2><ul>'
             + "".join(f"<li>{h(x)}</li>" for x in liste) + '</ul><table style="border-collapse:collapse;font-size:13px"><tr>'
             + "".join(f"<th {huc}>{h(x)}</th>" for x in bas) + "</tr>"
             + "".join("<tr>" + "".join(f"<td {huc}>{h(x)}</td>" for x in r) + "</tr>" for r in satir)
             + f'</table><p style="color:#666;font-size:12px">{h(not_)}</p></div>')
    return konu, metin, govde


def gonder(konu: str, metin: str, govde: str, adres: str, sifre: str, smtp=smtplib.SMTP_SSL) -> None:
    m = EmailMessage()
    m["Subject"], m["From"], m["To"] = konu, adres, adres
    m.set_content(metin)
    m.add_alternative(govde, subtype="html")
    with smtp("smtp.gmail.com", 465, timeout=30) as s:
        s.login(adres, sifre.replace(" ", ""))
        s.send_message(m)


def sirasi_mi(gun: pd.Timestamp, simdi: pd.Timestamp, kok: Path = kayit.IT_DIZINI) -> bool:
    """Bugünün maili gitmediyse: bütün modeller kaydettiyse hemen, etmediyse SON_SAAT'ten sonra."""
    damga = kok / DAMGA
    if damga.exists() and damga.read_text(encoding="utf-8").strip() >= f"{gun:%Y-%m-%d}":
        return False
    hepsi = all((z := kayit.zinciri_oku(d)).size and z["tarih"].iloc[-1] >= f"{gun:%Y-%m-%d}" for d in modelleri_bul(kok).values())
    return hepsi or simdi.tz_localize(None) >= gun + pd.Timedelta(hours=SON_SAAT)


def _damgala(gun: pd.Timestamp, kok: Path = kayit.IT_DIZINI) -> None:
    yol = kok / DAMGA
    yol.write_text(f"{gun:%Y-%m-%d}\n", encoding="utf-8")
    if os.getenv("GITHUB_ACTIONS") != "true":
        return
    for k in (["add", "--", str(yol)], ["commit", "-m", f"İleri test: {gun:%Y-%m-%d} durum maili gönderildi", "--", str(yol)],
              ["pull", "--rebase", "--autostash", "origin", "main"], ["push", "origin", "HEAD"]):
        s = subprocess.run(["git", *k], cwd=config.KOK_DIZIN, capture_output=True, text=True, encoding="utf-8", timeout=180)
        if s.returncode:
            log.warning("Mail damgası gönderilemedi (git %s): %s", k[0], (s.stdout + s.stderr).strip()[:200])
            return


def main() -> None:
    ayr = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ayr.add_argument("--goster", action="store_true", help="göndermeden ekrana yaz")
    arg = ayr.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    simdi = pd.Timestamp.now(tz=config.SAAT_DILIMI)
    gun = rapor_gunu(simdi)
    adres, sifre = os.getenv("MAIL_ADRES", "").strip(), os.getenv("MAIL_SIFRE", "").strip()
    if not arg.goster and not (adres and sifre):
        log.info("MAIL_ADRES / MAIL_SIFRE tanımlı değil; durum maili atlandı.")
        return
    if not arg.goster and not sirasi_mi(gun, simdi):
        log.info("%s durum maili zaten gitti ya da kayıtlar bekleniyor.", gun.date())
        return
    from src.models import deney
    veri, _, _, _ = deney.onbellekten_veri()
    konu, metin, govde = icerik(gun, *durum_topla(gun, veri))
    if arg.goster:
        print(metin)
        return
    gonder(konu, metin, govde, adres, sifre)
    log.info("Durum maili gönderildi: %s", konu)
    _damgala(gun)


if __name__ == "__main__":
    main()
