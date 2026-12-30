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
from src.features.indicators import HEDEF_UFKU
from src.ileri_test import akademik, kayit, makale, ogrenen, sonuc
from src.ileri_test.karsilastirma import gunluk_auc

log = logging.getLogger("ileri_test")
SON_SAAT = 22            # eksik kayıt varsa bu saate kadar beklenir
SON_GUN = 10             # "son dönem" penceresi: sonucu belli olan son 10 tahmin günü
ZAYIF_SIRALAMA = 0.47    # son 10 günün ortalaması bunun altındaysa uyarı (0,50 = yazı tura)
VARYANT = "ogrenen_ozet.json"  # 5 versiyon x 4 modelin geçmiş veri denemesi (bilgisayarda hazırlanır)
CANLI_KLASOR = {"Donmuş": "", "Günlük": "gunluk/", "Haftalık": "haftalik/", "İki haftalık": "iki_haftalik/", "Aylık": "aylik/"}
SURUM_ADI = {k.rstrip("/"): ad for ad, k in CANLI_KLASOR.items()}
# Tarihi her yıl aynı olan tam gün tatiller (ay, gün); dini bayramlar burada yok
SABIT_TATIL = [(1, 1), (4, 23), (5, 1), (5, 19), (7, 15), (8, 30), (10, 29)]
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


def islem_gunu_ekle(gun: pd.Timestamp, n: int) -> pd.Timestamp:
    """gun'den n iş günü sonrası; hafta sonu ve sabit tarihli tatiller atlanır."""
    tatil = [pd.Timestamp(yil, a, g) for yil in (gun.year, gun.year + 1) for a, g in SABIT_TATIL]
    return gun + pd.offsets.CustomBusinessDay(n, holidays=tatil)


def egitim_uyarilari(gun: pd.Timestamp, kok: Path = kayit.IT_DIZINI) -> list[str]:
    """Öğrenen kopyaların o akşamki eğitim uyarıları (ogrenen.py yazar)."""
    yol = kok / ogrenen.UYARI
    if not yol.exists():
        return []
    u = json.loads(yol.read_text(encoding="utf-8"))
    return [f"öğrenen kopya: {x}" for x in u["uyarilar"]] if u["gun"] == f"{gun:%Y-%m-%d}" else []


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
            "siralama": siralama, "guclu": len(guclu), "guclu_isabet": guclu["gercek_yon"].mean(), "egitim": egitim, "sorun": sorun, "sonuc": s,
            "ilk_sonuc": islem_gunu_ekle(t["tahmin_tarihi"].min(), 1 + HEDEF_UFKU)}


def durum_topla(gun: pd.Timestamp, veri: dict, kok: Path = kayit.IT_DIZINI) -> tuple[dict[str, dict], list[str]]:
    modeller, sorunlar = {}, []
    for ad, dizin in modelleri_bul(kok).items():
        try:
            modeller[ad] = model_durumu(dizin, gun, veri)
            sorunlar += [f"{ad}: {x}" for x in modeller[ad]["sorun"]]
        except Exception as hata:   # bir modelin okunamaması maili durdurmaz, sorun olarak yazılır
            log.exception("%s durumu okunamadı", ad)
            sorunlar.append(f"{ad}: durumu okunamadı ({type(hata).__name__})")
    try:
        sorunlar += egitim_uyarilari(gun, kok)
    except (KeyError, TypeError, ValueError):
        sorunlar.append("öğrenen kopyaların uyarı dosyası okunamadı")
    acilis = (kok / "acilislar" / f"{gun:%Y-%m-%d}.csv").exists()
    if not acilis:
        sorunlar.append(f"{gun:%d.%m} açılış fiyatları kaydedilmedi")
    if modeller and not acilis and all(m["bugun"] == 0 for m in modeller.values()):
        sorunlar = [f"{gun:%d.%m} için hiç kayıt yok. Borsa tatilse normal; değilse GitHub Actions'a bak.",
                    *(x for x in sorunlar if "YOK" not in x and "açılış" not in x)]
    return modeller, sorunlar


def _y(x) -> str:
    return "–" if x is None or pd.isna(x) else f"%{100 * x:.1f}".replace(".", ",")


def varyant_tablosu(modeller: dict[str, dict], kok: Path = kayit.IT_DIZINI) -> tuple[str, list[list[str]]] | None:
    """Bütün versiyonların tablosu: canlıda mı, geçmiş veri denemesinde ne yaptı. Dosya yoksa ya da bozuksa None."""
    try:
        o = json.loads((kok / VARYANT).read_text(encoding="utf-8"))
        satir = [["Versiyon", "Model", "Canlıda", "Deneme eğitimi", "İsabet", "Hep yükselir", "Donmuşa göre", "Sıralama gücü", "Güçlü al isabeti"]]
        for v in o["varyantlar"]:
            canli = modeller.get(CANLI_KLASOR[v["versiyon"]] + v["model"])
            fark = "–" if v["fark"] is None or v["versiyon"] == "Donmuş" else f"{100 * v['fark']:+.2f} puan".replace(".", ",")
            satir.append([v["versiyon"], v["model"], "hayır" if canli is None else "evet" if canli["bugun"] else "evet, bugün kayıt yok",
                          v["durum"], _y(v["isabet"]), _y(v["hep_yukselir"]), fark,
                          "–" if v["siralama"] is None else f"{v['siralama']:.3f}".replace(".", ","), _y(v["guclu_isabet"])])
        return f"Tüm varyantlar: geçmiş veri denemesi (2021-2026, son güncelleme {o['hazirlanma']})", satir
    except FileNotFoundError:
        return None
    except (KeyError, TypeError, ValueError):
        log.exception("%s okunamadı; mail bu tablo olmadan gidiyor.", VARYANT)
        return None


def _g(x) -> str:
    return "–" if pd.isna(x) else f"{100 * x:+.1f}%".replace(".", ",")


def _hisse_listesi(t: pd.DataFrame, yaz) -> str:
    return ", ".join(yaz(x) for _, x in t.iterrows()) or "yok"


def dusus_nedeni(x: pd.Series, ortalama: float) -> str:
    """Düşen 'güçlü al' için olası açıklama: düşüşün en az yarısı 100 hissenin ortalama düşüşü kadarsa piyasa, değilse hisseye özgü."""
    neden = "piyasa geneli" if ortalama < 0 and ortalama <= x["gerceklesen_getiri"] / 2 else "hisseye özgü"
    return f"{neden} (piyasa ort. {_g(ortalama)})"


def donem_getirisi(df: pd.DataFrame | None, tahmin_gunu: pd.Timestamp, son: pd.Timestamp) -> float:
    """Tahminden sonraki ilk açılıştan son günün kapanışına getiri (açık sinyallerin anlık getirisiyle aynı kural)."""
    if df is None:
        return np.nan
    d = df[(df.index > tahmin_gunu) & (df.index <= son)]
    return d["duz_kapanis"].iloc[-1] / d["duz_acilis"].iloc[0] - 1 if len(d) else np.nan


def ayrintilar(gun: pd.Timestamp, modeller: dict[str, dict], endeks: pd.DataFrame | None = None) -> list[tuple[str, list[list[str]]]]:
    """Ek tablolar: bugünün sinyalleri, açık sinyaller, gün gün isabet, yanılınan güçlü al'lar."""
    bugun, acik, yanlis, gunluk = [["Model", "Güçlü al", "En düşük olasılıklı 5 hisse"]], [["Model", "Tahmin günü", "Hisseler ve şu ana kadarki getirileri", "Ortalaması", "Tüm hisseler", "XU100"]], \
        [["Model", "Tahmin günü", "Hisse", "Olasılık", "5 günlük getiri", "Olası neden"]], {}
    for ad, m in modeller.items():
        s = m["sonuc"]
        b = s[s["tahmin_tarihi"] == gun].sort_values("yukselis_olasiligi", ascending=False)
        olasilik = lambda x: f"{x['kod']} {_y(x['yukselis_olasiligi'])}"
        bugun.append([ad, _hisse_listesi(b[b["sinyal"] == "güçlü al"], olasilik), _hisse_listesi(b.tail(5).iloc[::-1], olasilik)])
        guclu = s[s["sinyal"] == "güçlü al"].sort_values(["tahmin_tarihi", "yukselis_olasiligi"], ascending=[False, False])
        for g, x in guclu[guclu["gerceklesen_getiri"].isna() & (guclu["tahmin_tarihi"] < gun)].groupby("tahmin_tarihi", sort=False):
            acik.append([ad, f"{g:%d.%m}", _hisse_listesi(x, lambda h: f"{h['kod']} {_g(h['anlik_getiri'])}"), _g(x["anlik_getiri"].mean()),
                         _g(s.loc[s["tahmin_tarihi"] == g, "anlik_getiri"].mean()), _g(donem_getirisi(endeks, g, gun))])
        c = s[s["gerceklesen_getiri"].notna()]
        ort = c.groupby("tahmin_tarihi")["gerceklesen_getiri"].mean()
        son = sorted(ort.index)[-SON_GUN:]
        for _, x in guclu[guclu["tahmin_tarihi"].isin(son[-5:]) & (guclu["gerceklesen_getiri"] < 0)].iterrows():
            yanlis.append([ad, f"{x['tahmin_tarihi']:%d.%m}", x["kod"], _y(x["yukselis_olasiligi"]), _g(x["gerceklesen_getiri"]),
                           dusus_nedeni(x, ort[x["tahmin_tarihi"]])])
        for g in son:
            t = c[c["tahmin_tarihi"] == g]
            gunluk.setdefault(g, {"Hep yükselir": _y(t["gercek_yon"].mean()), "Ort. getiri": _g(ort[g])})[ad] = \
                f"{_y(t['model_dogru'].mean())} (sıralama {gunluk_auc(t):.2f})".replace("0.", "0,")
    gruplar = {}
    for ad in modeller:
        gruplar.setdefault(ad.rpartition("/")[0], []).append(ad)
    gun_tablolari = []
    for grup, adlar in gruplar.items():     # her versiyon ayrı tablo; 20 sütunluk tablo telefonda okunmaz
        satirlar = [[f"{g:%d.%m}", v["Hep yükselir"], v["Ort. getiri"], *(v.get(a, "–") for a in adlar)]
                    for g, v in sorted(gunluk.items(), reverse=True)[:SON_GUN] if any(a in v for a in adlar)]
        gun_tablolari.append((f"Sonucu belli olan son günler: isabet ({SURUM_ADI.get(grup, grup)})", [["Tahmin günü", "Hep yükselir", "Ort. getiri", *adlar], *satirlar]))
    uc = [akademik.UC_BAS, *filter(None, (akademik.uc_satiri(ad, akademik.bitenler(m["sonuc"], gun)) for ad, m in modeller.items()))]
    hepsi = [(f"{gun:%d.%m} sinyalleri", bugun), ("Sonucu beklenen güçlü al sinyalleri", acik),
             (f"En yüksek ve en düşük olasılıklı {akademik.UC_HISSE} hissenin 5 günlük ortalama getirisi (keşif amaçlı)", uc), *gun_tablolari, ("Yükselir deyip düşenler (güçlü al, son 5 sonuç günü)", yanlis)]
    return [(b, t) for b, t in hepsi if len(t) > 1]


def icerik(gun: pd.Timestamp, modeller: dict[str, dict], sorunlar: list[str],
           ekler: list[tuple[str, list[list[str]]]] = ()) -> tuple[str, str, str]:
    """(konu, düz metin, html)"""
    konu = f"BIST asistan {gun:%d.%m.%Y}: " + (f"{len(sorunlar)} sorun var" if sorunlar else "sorun yok")
    bas = ["Model", "Bugün", "Güçlü al", "Biten gün", "İsabet", "Hep yükselir", "Hep düşer", f"Son {SON_GUN} gün", "Güçlü al isabeti", "Eğitim sonu"]
    satir = [[ad, f"{m['bugun']} hisse" if m["bugun"] else "YOK", str(m["guclu_bugun"]), str(m["gun"]), _y(m["isabet"]), _y(m["hep_yukselir"]),
              _y(1 - m["hep_yukselir"]), _y(m["son_isabet"]), f"{_y(m['guclu_isabet'])} ({m['guclu']})", m["egitim"] or "–"] for ad, m in modeller.items()]
    not_ = ("İsabet, sonucu belli olan tahminlerin doğru çıkma oranıdır; yanındaki 'hep yükselir' ve 'hep düşer' oranlarından büyük olanla karşılaştırılmalı. "
            "Sıralama gücü: yükselen hisseye düşenden yüksek olasılık verme oranı (0,50 yazı tura). "
            "Güçlü al: olasılık %60'ın üstü. Getirilere işlem maliyeti dahil değildir. Düşüş nedeni kesin değil, olası açıklamadır. "
            "Modellerin biten gün sayısı farklıysa isabetleri doğrudan karşılaştırılamaz. Yatırım tavsiyesi değildir.")
    liste = list(sorunlar) or ["Bütün modeller bugünü kaydetti, kayıtlar sağlam."]
    bos = {}
    for ad, m in modeller.items():
        if m["gun"] == 0:
            bos.setdefault(m["ilk_sonuc"], []).append(ad)
    liste += [f"{', '.join(adlar)}: isabeti henüz boş, çünkü bir tahminin sonucu {HEDEF_UFKU} işlem günü sonra belli olur. İlk sonuç {g:%d.%m} akşamı beklenir (dini bayram ya da ek tatil varsa kayar)."
              for g, adlar in bos.items()]
    metin = "\n".join([konu, "", *(f"- {x}" for x in liste), "", "Canlı test", " | ".join(bas), *(" | ".join(r) for r in satir),
                       *(x for b, t in ekler for x in ["", b, *(" | ".join(r) for r in t)]), "", not_])
    h = html.escape
    huc = 'style="padding:6px 10px;border-bottom:1px solid #ddd;text-align:left"'
    renk = "#b3261e" if sorunlar else "#1b6e3c"
    def tablo(baslik, basliklar, satirlar):
        return (f'<h3 style="font-size:15px;margin:22px 0 6px">{h(baslik)}</h3><table style="border-collapse:collapse;font-size:13px"><tr>'
                + "".join(f"<th {huc}>{h(x)}</th>" for x in basliklar) + "</tr>"
                + "".join("<tr>" + "".join(f"<td {huc}>{h(x)}</td>" for x in r) + "</tr>" for r in satirlar) + "</table>")

    govde = (f'<div style="font-family:Arial,sans-serif;font-size:14px;color:#222"><h2 style="font-size:18px;color:{renk}">{h(konu)}</h2><ul>'
             + "".join(f"<li>{h(x)}</li>" for x in liste) + "</ul>" + tablo("Canlı test", bas, satir)
             + "".join(tablo(b, t[0], t[1:]) for b, t in ekler)
             + f'<p style="color:#666;font-size:12px">{h(not_)}</p></div>')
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


def akademik_ekle(gun: pd.Timestamp, simdi: pd.Timestamp, modeller: dict, sorunlar: list[str], veri: dict, endeks, kur, makro, haberler,
                  yazilsin: bool, kok: Path = kayit.IT_DIZINI, dizin: Path = akademik.DIZIN, rapor_yolu: Path = makale.YOL, **ek) -> tuple[str, list[Path]]:
    """Akademik günlüğün metni ve yazılan dosyalar. Metindeki sayı uyuşmazlıkları sorunlar listesine eklenir."""
    kopyalar = {ad: m for ad, m in modeller.items() if "/" in ad}
    modeller = {ad: m for ad, m in modeller.items() if "/" not in ad}      # günlüğün ana bölümleri dondurulmuş modeller içindir
    metin, degisen, uyari = makale.guncelle(gun, modeller, endeks, rapor_yolu, dizin=dizin)
    sorunlar += [f"akademik rapor: {x}" for x in uyari]
    isler = makale.cuma_isleri(gun, modeller, endeks, metin, uyari, dizin) if gun.dayofweek == 4 else []
    dizinler = modelleri_bul(kok)
    gunluk = akademik.rapor(gun, modeller, {ad: dizinler[ad] for ad in modeller}, sorunlar, veri, endeks, kur, makro, haberler, simdi, kok, dizin,
                            makale_degisen=degisen, makale_isleri=isler, kopyalar=kopyalar, **ek)
    if not yazilsin:
        return gunluk, []
    yol, gunluk = akademik.yaz(gun, gunluk, dizin)
    rapor_yolu.write_text(metin, encoding="utf-8", newline="\n")
    return gunluk, [yol, rapor_yolu]


def _damgala(gun: pd.Timestamp, kok: Path = kayit.IT_DIZINI, ek_dosyalar: list[Path] = ()) -> None:
    yol = kok / DAMGA
    yol.write_text(f"{gun:%Y-%m-%d}\n", encoding="utf-8")
    yollar = [str(y) for y in (yol, *ek_dosyalar)]
    if os.getenv("GITHUB_ACTIONS") != "true":
        return
    for k in (["add", "--", *yollar], ["commit", "-m", f"İleri test: {gun:%Y-%m-%d} durum maili ve akademik günlük", "--", *yollar],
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
    from src.data import kap
    from src.models import deney
    veri, endeks, kur, makro = deney.onbellekten_veri()
    modeller, sorunlar = durum_topla(gun, veri)
    gunluk, dosyalar = "", []
    try:
        gunluk, dosyalar = akademik_ekle(gun, simdi, modeller, sorunlar, veri, endeks, kur, makro, kap.oku(), yazilsin=not arg.goster)
    except Exception as hata:   # akademik bölüm hazırlanamasa da durum maili gider
        log.exception("Akademik günlük hazırlanamadı.")
        sorunlar.append(f"akademik günlük hazırlanamadı ({type(hata).__name__})")
    konu, metin, govde = icerik(gun, modeller, sorunlar, [*ayrintilar(gun, modeller, endeks), *filter(None, [varyant_tablosu(modeller)])])
    if gunluk:
        metin, govde = f"{metin}\n\n{gunluk}", govde + '<hr style="margin:28px 0">' + akademik.html_yap(gunluk)
    if arg.goster:
        print(metin)
        return
    gonder(konu, metin, govde, adres, sifre)
    log.info("Durum maili gönderildi: %s", konu)
    _damgala(gun, ek_dosyalar=dosyalar)


if __name__ == "__main__":
    main()
