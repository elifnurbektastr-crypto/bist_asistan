"""Akademik günlük: her işlem günü için docs/akademik-gunluk/YYYY-AA-GG.md; aynı metin durum mailine eklenir.

Bütün sayılar kayıtlardan hesaplanır; hesaplanamayan değere nedeniyle birlikte "yok" yazılır. Yazılmış rapor değiştirilmez.
Elle yazılan girdiler (isteğe bağlı):
  docs/akademik-gunluk/gelistirme/YYYY-AA-GG.md   o gün yapılan değişiklik ve denemeler (başlıklar "### " ile)
  docs/akademik-gunluk/duzeltme/YYYY-AA-GG.md     önceki bir rapordaki hatanın düzeltme notu
"""

import html
import json
import logging
import re
import subprocess
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import numpy as np
import pandas as pd

from src import config
from src.features.indicators import HEDEF_UFKU
from src.ileri_test import kayit
from src.ileri_test.karsilastirma import gunluk_auc

log = logging.getLogger("ileri_test")
DIZIN = config.KOK_DIZIN / "docs" / "akademik-gunluk"
MALIYET = 0.003           # al-sat toplamı
UC_HISSE = 10            # sıralamanın iki ucundan alınan hisse sayısı
BLOK, TEKRAR, TOHUM = 5, 5000, 2026   # 5 günlük getiriler örtüştüğü için ardışık 5 günlük bloklar
EN_AZ_GUN = 10            # bundan az biten günde güven aralığı hesaplanmaz
YETERLI_GUN = 30          # bundan az günde aralık "az gün" uyarısı taşır ve yorumda kullanılmaz
KESIM = pd.Timedelta(hours=19, minutes=35)
SERMAYE = "Sermaye Artırım|Bölünme|Bedelsiz"


# --- Biçim ------------------------------------------------------------------------------------------------------------

def yok(neden: str) -> str:
    return f"yok ({neden})"


def y(x, ondalik: int = 1) -> str:
    return "yok" if x is None or pd.isna(x) else f"%{100 * x:.{ondalik}f}".replace(".", ",").replace("%-", "-%")


def g(x, ondalik: int = 2) -> str:
    return "yok" if x is None or pd.isna(x) else f"{100 * x:+.{ondalik}f}%".replace(".", ",")


def s(x, ondalik: int = 3) -> str:
    return "yok" if x is None or pd.isna(x) else f"{x:.{ondalik}f}".replace(".", ",")


def n(x) -> str:
    """Adet; binlik ayırıcı nokta (119.425)."""
    return f"{int(x):,}".replace(",", ".")


def tablo(basliklar: list[str], satirlar: list[list]) -> list[str]:
    h = lambda x: str(x).replace("|", "/")
    return ["| " + " | ".join(map(h, basliklar)) + " |", "|" + "---|" * len(basliklar), *("| " + " | ".join(map(h, r)) + " |" for r in satirlar), ""]


# --- Ölçüler ----------------------------------------------------------------------------------------------------------

def getiri(df: pd.DataFrame | None, tahmin_gunu: pd.Timestamp, sutun: str = "duz_acilis") -> float:
    """Tahmin gününden sonraki ilk açılıştan 5 işlem günü sonraki açılışa getiri (modellerle aynı kural)."""
    if df is None:
        return np.nan
    i = df.index.searchsorted(tahmin_gunu, side="right")
    return df[sutun].iloc[i + HEDEF_UFKU] / df[sutun].iloc[i] - 1 if i + HEDEF_UFKU < len(df) else np.nan


def olc(t: pd.DataFrame, endeks: pd.DataFrame | None) -> dict:
    """Sonucu belli olan satırlardan (sonuc.sonuclari_hesapla çıktısı) bütün ölçüler. AUC günlerin ortalamasıdır."""
    auc = pd.Series({d: gunluk_auc(x) for d, x in t.groupby("tahmin_tarihi")}, dtype=float).dropna()
    gl = t[t["sinyal"] == "güçlü al"]
    e = pd.Series({d: getiri(endeks, d) for d in sorted(t["tahmin_tarihi"].unique())}, dtype=float)
    return {"gun": t["tahmin_tarihi"].nunique(), "tahmin": len(t), "dogruluk": t["model_dogru"].mean(), "hep_yukselir": t["gercek_yon"].mean(),
            "hep_duser": 1 - t["gercek_yon"].mean(), "auc": auc.mean(), "auc_gunluk": auc, "guclu": len(gl), "guclu_isabet": gl["gercek_yon"].mean(),
            "guclu_getiri": gl["gerceklesen_getiri"].mean(), "guclu_net": gl["gerceklesen_getiri"].mean() - MALIYET,
            "tum_getiri": t["gerceklesen_getiri"].mean(), "xu100": e.mean() if e.notna().all() and len(e) else np.nan}


def auc_araligi(auc: pd.Series) -> tuple[float, float] | None:
    """Günlük AUC ortalamasının %95 aralığı: dairesel blok bootstrap. Gün azsa None."""
    x = auc.to_numpy(dtype=float)
    if len(x) < EN_AZ_GUN:
        return None
    uretec = np.random.default_rng(TOHUM)
    bas = uretec.integers(0, len(x), (TEKRAR, int(np.ceil(len(x) / BLOK))))
    yer = ((bas[:, :, None] + np.arange(BLOK)) % len(x)).reshape(TEKRAR, -1)[:, :len(x)]
    return tuple(np.percentile(x[yer].mean(axis=1), [2.5, 97.5]))


def aralik(auc: pd.Series) -> str:
    a = auc_araligi(auc)
    return yok(f"{len(auc)} biten gün, en az {EN_AZ_GUN} gerekir") if a is None else f"[{s(a[0])}; {s(a[1])}]" + (f" (az gün: {len(auc)})" if len(auc) < YETERLI_GUN else "")


def sifir_noktasi(o: dict[str, dict]) -> tuple[list[str], list[str]]:
    """Yeterli günü olan modellerden AUC aralığı 0,50'yi içerenler ve içermeyenler."""
    ar = {ad: auc_araligi(q["auc_gunluk"]) for ad, q in o.items() if len(q["auc_gunluk"]) >= YETERLI_GUN}
    return [ad for ad, a in ar.items() if a[0] <= 0.5 <= a[1]], [ad for ad, a in ar.items() if not a[0] <= 0.5 <= a[1]]


def bitenler(t: pd.DataFrame, gun: pd.Timestamp) -> pd.DataFrame:
    """Rapor gününe kadar sonucu belli olan satırlar; hisselerin en az %90'ı sonuçlanmamış günler girmez."""
    b = t[t["gerceklesen_getiri"].notna() & (t["cikis_tarihi"] <= gun)]
    pay = b.groupby("tahmin_tarihi").size() / t.groupby("tahmin_tarihi").size()
    return b[b["tahmin_tarihi"].isin(pay.index[pay >= 0.9])]


def uc_farki(t: pd.DataFrame, n: int = UC_HISSE) -> pd.DataFrame:
    """Gün gün: en yüksek ve en düşük olasılıklı n hissenin ortalama 5 günlük getirisi ve farkı. Hissesi 2n'den az gün girmez."""
    satir = {}
    for d, x in t.groupby("tahmin_tarihi"):
        x = x[x["gerceklesen_getiri"].notna()].sort_values(["yukselis_olasiligi", "kod"], ascending=[False, True])
        if len(x) >= 2 * n:
            ust, alt = x["gerceklesen_getiri"].head(n).mean(), x["gerceklesen_getiri"].tail(n).mean()
            satir[d] = {"ust": ust, "alt": alt, "fark": ust - alt}
    return pd.DataFrame.from_dict(satir, orient="index", columns=["ust", "alt", "fark"])


UC_BAS = ["Model", "Biten gün", f"En yüksek {UC_HISSE}", f"En düşük {UC_HISSE}", "Fark", "Farkın artı olduğu gün"]


def uc_satiri(ad: str, t: pd.DataFrame) -> list[str] | None:
    u = uc_farki(t)
    return [ad, str(len(u)), g(u["ust"].mean()), g(u["alt"].mean()), g(u["fark"].mean()), str(int((u["fark"] > 0).sum()))] if len(u) else None


OLCU_BAS = ["Model", "Tahmin", "Doğruluk", "Hep yükselir", "Hep düşer", "Günlük AUC", "Güçlü al", "Güçlü al isabeti", "Güçlü al ort. 5g getiri",
            "Maliyet sonrası (%0,30)", "Tüm hisseler ort.", "XU100"]


def olcu_satiri(ad: str, o: dict) -> list[str]:
    bos = "yok (güçlü al yok)"
    return [ad, n(o["tahmin"]), y(o["dogruluk"]), y(o["hep_yukselir"]), y(o["hep_duser"]), s(o["auc"]), n(o["guclu"]), y(o["guclu_isabet"]) if o["guclu"] else bos,
            g(o["guclu_getiri"]) if o["guclu"] else bos, g(o["guclu_net"]) if o["guclu"] else bos, g(o["tum_getiri"]), g(o["xu100"])]


# --- Bölümler ---------------------------------------------------------------------------------------------------------

def _git(*k: str) -> str:
    r = subprocess.run(["git", *k], cwd=config.KOK_DIZIN, capture_output=True, text=True, encoding="utf-8", timeout=120)
    return r.stdout.strip() if r.returncode == 0 else ""


def _surum(paket: str) -> str:
    try:
        return version(paket)
    except PackageNotFoundError:
        return yok("kurulu değil")


def islem_gunleri(endeks: pd.DataFrame, bas: pd.Timestamp, son: pd.Timestamp) -> pd.DatetimeIndex:
    return endeks.index[(endeks.index >= bas) & (endeks.index <= son)]


def kunye(gun, modeller, dizinler, endeks, simdi) -> list[str]:
    ilk = min(m["sonuc"]["tahmin_tarihi"].min() for m in modeller.values())
    satir = []
    for ad, m in modeller.items():
        b = json.loads((dizinler[ad] / "model_surumu.json").read_text(encoding="utf-8")) if (dizinler[ad] / "model_surumu.json").exists() else {}
        dosya = dizinler[ad] / "model" / b.get("dosya", "-")
        durum = yok("model dosyası bulunamadı") if not dosya.exists() else "eşleşti" if kayit.dosya_hash(dosya) == b["sha256"] else "UYUŞMUYOR"
        t = m["sonuc"]["tahmin_tarihi"]
        satir.append([ad, b.get("surum", yok("sürüm kaydı yok")), b.get("egitim_son_tarih", yok("kayıt yok")), f"`{b.get('sha256', '-')}`", durum, f"{t.min():%d.%m.%Y}", t.nunique()])
    return ["## 1. Künye", "", f"- Tarih: {gun:%d.%m.%Y}", f"- Canlı testin {len(islem_gunleri(endeks, ilk, gun))}. işlem günü (ilk tahmin {ilk:%d.%m.%Y})",
            f"- Raporun üretildiği saat: {simdi:%d.%m.%Y %H:%M} (İstanbul)", f"- Kod sürümü (git): `{_git('rev-parse', 'HEAD') or yok('git okunamadı')}`",
            f"- lightgbm {_surum('lightgbm')}, scikit-learn {_surum('scikit-learn')}", "",
            *tablo(["Model", "Sürüm", "Eğitim sonu", "Dosya parmak izi (SHA-256)", "Parmak izi kontrolü", "İlk tahmin", "Kayıtlı gün"], satir)]


def veri_durumu(gun, modeller, dizinler, veri, endeks, makro, haberler, sorunlar, kok, referans) -> list[str]:
    ilk = modeller[next(iter(modeller))]["sonuc"]
    var = set(ilk.loc[ilk["tahmin_tarihi"] == gun, "kod"])
    evren = config.hisse_evreni()
    neden = lambda k: "fiyat verisi yok" if (d := veri.get(f"{k}.IS")) is None else "o günün fiyatı gelmedi" if gun not in d.index else \
        "60 günlük geçmişi yok" if d.index.searchsorted(gun) < 60 else "neden kayıtlarda yok"
    eksik = [f"{k} ({neden(k)})" for k in evren if k not in var]
    onceki = endeks.index[endeks.index < gun]
    bas = (onceki[-1] if len(onceki) else gun - pd.Timedelta(days=1)) + KESIM
    son = gun + KESIM
    c = ["## 2. Veri durumu", "", f"- Tahmin edilen hisse: {len(var)} / {len(evren)}; eksik: {', '.join(eksik) or 'yok'}"]
    if haberler is None:
        c.append(f"- KAP haberi: {yok('haber dosyası okunamadı')}")
        sermaye = yok("haber dosyası okunamadı")
    else:
        h = haberler[(haberler["zaman"] > bas) & (haberler["zaman"] <= son)]
        e = h[h["durum"] == "etiketlendi"]["etiket"].value_counts()
        c.append(f"- KAP bildirimi ({bas:%d.%m %H:%M} - {son:%d.%m %H:%M}): {len(h)} toplandı, {int(e.sum())} tanesi kuralla etiketlenip v3 ve v4'te kullanıldı "
                 f"(olumlu {e.get('olumlu', 0)}, olumsuz {e.get('olumsuz', 0)}, nötr {e.get('nötr', 0)})")
        a = h[h["baslik"].fillna("").str.contains(SERMAYE)]
        sermaye = "; ".join(f"{k} ({b})" for k, b in a[["kod", "baslik"]].drop_duplicates().itertuples(index=False)) or "bildirim yok"
    f = kok / "v4" / "temel" / "yayinlar.csv"
    if f.exists():
        z = pd.read_csv(f, parse_dates=["zaman"])
        z = z[(z["zaman"] > bas) & (z["zaman"] <= son)]
        c.append(f"- Yeni bilanço: {len(z)}" + (f" ({', '.join(z['kod'])})" if len(z) else ""))
    else:
        c.append(f"- Yeni bilanço: {yok('yayın tarihi dosyası bulunamadı')}")
    bugun = {k.replace(".IS", ""): d.loc[:gun] for k, d in veri.items() if gun in d.index}
    bol = [f"{k} (oran {s(d['bolunme'].iloc[-1], 4)})" for k, d in bugun.items() if "bolunme" in d and d["bolunme"].iloc[-1] > 0]
    sicrama = [f"{k} {g(r, 1)}" for k, d in bugun.items() if len(d) > 1 and abs(r := d["duz_kapanis"].iloc[-1] / d["duz_kapanis"].iloc[-2] - 1) > 0.105]
    c += [f"- Bölünme (fiyat kaynağı): {', '.join(bol) or 'yok'}", f"- Sermaye artırımı veya bölünme (KAP başlıkları): {sermaye}",
          f"- Fiyat limiti (%10) dışında günlük değişim, olası veri hatası: {', '.join(sicrama) or 'yok'}", f"- Veri gecikmesi: {makro_gecikmesi(gun, makro) or 'yok'}", f"- Saptanan sorunlar: {'; '.join(sorunlar) or 'yok'}", ""]
    satir = []
    kn = pd.read_csv(referans / "kacan_gunler.csv", index_col="tarih")["neden"].to_dict() if (referans / "kacan_gunler.csv").exists() else {}
    kacan = {}
    for ad in modeller:
        z = kayit.zinciri_oku(dizinler[ad])
        b = z[z["tarih"] == f"{gun:%Y-%m-%d}"]
        hata = kayit.dogrula(dizinler[ad])
        satir.append([ad, f"{pd.Timestamp(b['olusturma_zamani'].iloc[0]):%d.%m.%Y %H:%M:%S}" if len(b) else yok("bugün kayıt yapılmadı"), len(z), "sağlam" if not hata else "; ".join(hata)])
        for d in islem_gunleri(endeks, pd.Timestamp(z["tarih"].iloc[0]), gun):
            if f"{d:%Y-%m-%d}" not in set(z["tarih"]):
                kacan.setdefault(f"{d:%Y-%m-%d}", []).append(ad)
    c += tablo(["Model", "Tahminin kayıt saati", "Zincirdeki gün", "Zincir doğrulaması"], satir)
    c += ["Kaçırılan günler (sonradan doldurulmaz):", ""] if kacan else ["Kaçırılan gün: yok", ""]
    return c + (tablo(["Tarih", "Model", "Neden"], [[d, ", ".join(m), kn.get(d, yok("neden henüz kaydedilmedi"))] for d, m in sorted(kacan.items())]) if kacan else [])


def tahminler(gun, modeller) -> list[str]:
    b = {ad: x for ad, m in modeller.items() if len(x := m["sonuc"][m["sonuc"]["tahmin_tarihi"] == gun])}
    c = ["## 3. Bugünkü tahminler", ""]
    if not b:
        return c + [f"Tahmin: {yok('bugün hiçbir model kayıt yapmadı')}", ""]
    satir = []
    for ad in modeller:
        if ad not in b:
            satir.append([ad, yok("bugün kayıt yok"), *["yok"] * 5])
            continue
        p, gl = b[ad]["yukselis_olasiligi"], b[ad][b[ad]["sinyal"] == "güçlü al"].sort_values("yukselis_olasiligi", ascending=False)
        satir.append([ad, y(p.mean()), y(p.min()), y(p.max()), y((p > 0.5).mean()), len(gl), ", ".join(f"{k} {y(q)}" for k, q in zip(gl["kod"], gl["yukselis_olasiligi"])) or "yok"])
    c += tablo(["Model", "Ort. olasılık", "En düşük", "En yüksek", "\"Yükselir\" payı", "Güçlü al", "Güçlü al hisseleri"], satir)
    yon = pd.DataFrame({ad: x.set_index("kod")["yukselis_olasiligi"] > 0.5 for ad, x in b.items()}).dropna()
    ayni = f"{y((yon.nunique(axis=1) == 1).mean())} ({len(yon)} hisse)" if len(b) > 1 else yok("tek model kayıt yaptı")
    return c + [f"{', '.join(b)} modellerinin hepsinin aynı yönü söylediği hisse oranı: {ayni}", ""]


def sonuclananlar(gun, modeller) -> dict[str, pd.DataFrame]:
    """Çıkış açılışı rapor günü olan tahminler."""
    return {ad: x for ad, m in modeller.items() if len(x := m["sonuc"][m["sonuc"]["cikis_tarihi"] == gun])}


def bugun_sonuclanan(gun, modeller, endeks) -> list[str]:
    b = sonuclananlar(gun, modeller)
    c = ["## 4. Bugün sonuçlanan tahminler", ""]
    if not b:
        return c + [f"Sonuçlanan tahmin: {yok(f'çıkışı bugüne denk gelen kayıtlı tahmin yok; sonuç {HEDEF_UFKU} işlem günü sonra belli olur')}", ""]
    c += tablo([OLCU_BAS[0], "Tahmin tarihi", *OLCU_BAS[1:]],
               [(lambda r: [r[0], ", ".join(f"{d:%d.%m.%Y}" for d in sorted(b[ad]["tahmin_tarihi"].unique())), *r[1:]])(olcu_satiri(ad, olc(b[ad], endeks))) if ad in b
                else [ad, yok("bugün sonuçlanan tahmini yok"), *["yok"] * 11] for ad in modeller])
    return c + ["Getiri: tahminden sonraki ilk açılıştan 5 işlem günü sonraki açılışa. XU100 getirisi temettü içermez.", ""]


def birikimli(gun, modeller, endeks) -> tuple[list[str], dict[str, dict]]:
    biten = {ad: bitenler(m["sonuc"], gun) for ad, m in modeller.items()}
    o = {ad: olc(x, endeks) for ad, x in biten.items() if len(x)}
    c = ["## 5. Birikimli sonuçlar", "", "Testin başından bugüne, sonucu belli olan bütün tahminler:", ""]
    if not o:
        return c + [f"Birikimli sonuç: {yok('henüz sonuçlanan tahmin yok')}", ""], o
    c += tablo([OLCU_BAS[0], "Biten gün", *OLCU_BAS[1:], "AUC %95 aralığı"],
               [(lambda r: [r[0], o[ad]["gun"], *r[1:], aralik(o[ad]["auc_gunluk"])])(olcu_satiri(ad, o[ad])) if ad in o else [ad, yok("henüz sonuçlanan günü yok"), *["yok"] * 12] for ad in modeller])
    c += [f"Aralık: günlük AUC ortalaması için {BLOK} günlük dairesel blok bootstrap, {n(TEKRAR)} tekrar. {YETERLI_GUN} günden az veriyle aralık gerçek belirsizliği olduğundan dar gösterir; bu durumda yorumda kullanılmaz.", "",
          "Yalnız ortak biten günler (adil karşılaştırma):", ""]
    adlar = list(modeller)
    gruplar = [adlar] + ([[a for a in adlar if a in o]] if set(o) != set(adlar) else []) + ([adlar[:3]] if len(adlar) > 3 and set(adlar) == set(o) else [])
    satir = []
    for grup in gruplar:
        if len(grup) < 2:
            continue
        ortak = set.intersection(*(set(biten[a]["tahmin_tarihi"]) for a in grup))
        ad = f"{grup[0]}-{grup[-1]}"
        if not ortak:
            satir.append([ad, "-", yok("ortak biten gün yok"), *["yok"] * 5])
        for a in grup if ortak else []:
            q = olc(biten[a][biten[a]["tahmin_tarihi"].isin(ortak)], endeks)
            satir.append([ad, a, q["gun"], y(q["dogruluk"]), y(q["hep_yukselir"]), s(q["auc"]), f"{y(q['guclu_isabet'])} ({q['guclu']})", g(q["guclu_net"])])
    c += tablo(["Karşılaştırma", "Model", "Ortak gün", "Doğruluk", "Hep yükselir", "Günlük AUC", "Güçlü al isabeti (sayı)", "Güçlü al getirisi, maliyet sonrası"], satir)
    if uc := [r for ad, x in biten.items() if (r := uc_satiri(ad, x))]:
        c += [f"En yüksek ve en düşük olasılıklı {UC_HISSE} hissenin 5 günlük ortalama getirisi (keşif amaçlı):", "", *tablo(UC_BAS, uc),
              "Bu ölçü 30.12.2026'da, ilk canlı sonuçlar görüldükten sonra eklendi. Maliyet dahil değildir ve ardışık günlerin dönemleri örtüşür; model seçiminde kullanılmaz.", ""]
    return c, o


def _degisim(df: pd.DataFrame | None, gun: pd.Timestamp) -> float:
    d = df.loc[:gun, "kapanis"].dropna() if df is not None else pd.Series(dtype=float)
    return d.iloc[-1] / d.iloc[-2] - 1 if len(d) > 1 and d.index[-1] == gun else np.nan


def makro_gecikmesi(gun, makro) -> str:
    """Boş metin: EVDS verisi güncel. Değilse gecikmenin açıklaması."""
    if makro is None or makro["politika_faizi"].dropna().empty:
        return "EVDS verisi okunamadı"
    son = makro["politika_faizi"].last_valid_index()
    return f"EVDS verisi {son:%d.%m.%Y} tarihinde kalmış" if gun - son > pd.Timedelta(days=7) else ""


def piyasa(gun, veri, endeks, kur, makro, referans) -> list[str]:
    d = pd.Series({k: x.loc[:gun, "duz_kapanis"].pct_change().iloc[-1] for k, x in veri.items() if gun in x.index and len(x.loc[:gun]) > 1}, dtype=float).dropna()
    e, u = _degisim(endeks, gun), _degisim(kur, gun)
    olay, eski = [], makro_gecikmesi(gun, makro)
    f = referans / "olay_takvimi.csv"
    if f.exists():
        t = pd.read_csv(f)
        olay += [f"{a} (kaynak: {k})" for a, k in t.loc[t["tarih"] == f"{gun:%Y-%m-%d}", ["olay", "kaynak"]].itertuples(index=False)]
    if makro is not None:
        onceki = endeks.index[endeks.index < gun]
        t = makro.dropna(subset=["tufe"])
        t = t[(t["tufe_yayin_tarihi"] <= gun) & (t["tufe_yayin_tarihi"] > (onceki[-1] if len(onceki) else gun))]
        olay += [f"{a:%m.%Y} TÜFE endeksi veriye girdi: {s(r['tufe'], 2)} (kaynak: TCMB EVDS, TP.TUKFIY2025.GENEL)" for a, r in t.iterrows()]
        p = makro.loc[:gun, "politika_faizi"].dropna()
        if len(p) > 1 and p.index[-1] > (onceki[-1] if len(onceki) else gun) - pd.Timedelta(days=1) and abs(p.iloc[-1] - p.iloc[-2]) >= 0.25:
            olay.append(f"Ortalama fonlama maliyeti %{s(p.iloc[-2], 2)} → %{s(p.iloc[-1], 2)} ({p.index[-1]:%d.%m}; kaynak: TCMB EVDS, TP.APIFON4)")
    bos = "TCMB kurul takviminde bugün olay yok" if eski else "takip edilen kaynaklarda (TCMB kurul takvimi, EVDS) kayıtlı olay yok"
    return ["## 6. Piyasa koşulları", "", f"- XU100 günlük değişim: {g(e) if pd.notna(e) else yok('endeksin bugünkü kapanışı veride yok')}",
            f"- USD/TRY günlük değişim: {g(u) if pd.notna(u) else yok('kurun bugünkü değeri veride yok')}",
            f"- Yükselen hisse oranı: {f'{y((d > 0).mean())} ({len(d)} hisse)' if len(d) else yok('bugünün fiyatları veride yok')}",
            f"- Önemli olay: {'; '.join(olay) or bos}", *([f"- Enflasyon ve fonlama faizi değişimi: {yok(eski)}"] if eski else []), ""]


def gunun_commitleri(gun: pd.Timestamp) -> list[str]:
    """O günün kod değişiklikleri; robotun kayıt commit'leri hariç. Buluttaki sığ kopyada geçmiş önce tamamlanır."""
    if _git("rev-parse", "--is-shallow-repository") == "true":
        _git("fetch", f"--shallow-since={gun - pd.Timedelta(days=8):%Y-%m-%d}", "origin", "main")
    c = _git("log", f"--since={gun:%Y-%m-%d} 00:00:00 +0300", f"--until={gun:%Y-%m-%d} 23:59:59 +0300", "--no-merges", "--format=%h|%an|%s")
    return [f"`{h}` {m}" for h, a, m in (x.split("|", 2) for x in c.splitlines()) if a != "ileri-test-bot"]


def gelistirme(gun, dizin, commitler: list[str]) -> list[str]:
    f = dizin / "gelistirme" / f"{gun:%Y-%m-%d}.md"
    c = ["## 7. Geliştirme günlüğü", ""]
    if f.exists():
        c += [f.read_text(encoding="utf-8").strip(), ""]
    elif commitler:
        c += [f"Açıklama: {yok('bugün kod değişti ama gerekçe kaydı yazılmadı')}. ELİFNUR DOLDURACAK", ""]
    else:
        c += ["Bugün değişiklik veya deneme kaydı yok.", ""]
    return c + (["Günün kod değişiklikleri:", "", *(f"- {x}" for x in commitler), ""] if commitler else [])


def _ve(adlar: list[str]) -> str:
    return " ve ".join(filter(None, [", ".join(adlar[:-1]), adlar[-1]]))


def kural_cumlesi(gun: pd.Timestamp, o: dict) -> str:
    """Canlı doğruluğun iki basit kurala göre yeri; tabloyla aynı sayılardan üretilir."""
    if not o:
        return "Henüz sonuçlanan canlı tahmin yok."
    yer = lambda a, b: "üstünde" if a > b + 1e-9 else "altında" if a < b - 1e-9 else "ile aynı düzeyde"
    grup, iyi = {}, {}
    for ad, q in o.items():
        grup.setdefault((yer(q["dogruluk"], q["hep_yukselir"]), yer(q["dogruluk"], q["hep_duser"])), []).append(ad)
        iyi.setdefault("hep yükselir" if q["hep_yukselir"] > q["hep_duser"] else "hep düşer" if q["hep_duser"] > q["hep_yukselir"] else "", []).append(ad)
    kural = lambda ad, k: f'"{ad}" kuralı {k}' if k.startswith("ile") else f'"{ad}" kuralının {k}'
    c = f"{gun:%d.%m.%Y} itibarıyla doğruluk " + "; ".join(f"{_ve(a)} için {kural('hep yükselir', u)}, {kural('hep düşer', d)}" for (u, d), a in grup.items()) + " kaldı."
    return c + " Biten günlerde basit kuralların iyi olanı " + "; ".join(f'{_ve(a)} için "{k}"' if k else f"{_ve(a)} için eşit" for k, a in iyi.items()) + " idi."


def as4_cumlesi(gun: pd.Timestamp, o: dict) -> str:
    """Doğruluğu iki basit kuralın iyi olanını geçen modeller."""
    if not o:
        return "Henüz sonuçlanan canlı tahmin yok."
    gecen = [ad for ad, q in o.items() if q["dogruluk"] > max(q["hep_yukselir"], q["hep_duser"]) + 1e-9]
    return f"{gun:%d.%m.%Y} itibarıyla doğruluk, " + (f"yalnız {_ve(gecen)} için iki basit kuralın iyi olanını geçti." if 0 < len(gecen) < len(o) else
                                                      "sonucu olan bütün modellerde iki basit kuralın iyi olanını geçti." if gecen else "hiçbir modelde iki basit kuralın iyi olanını geçmedi.")


def makale_notu(gun, modeller, o, endeks) -> list[str]:
    c = ["## 8. Makaleye not", ""]
    b = {ad: olc(x, endeks) for ad, x in sonuclananlar(gun, modeller).items()}
    if b:
        ilk = next(iter(b.values()))
        gunler = sorted({d for ad in b for d in modeller[ad]["sonuc"].loc[modeller[ad]["sonuc"]["cikis_tarihi"] == gun, "tahmin_tarihi"]})
        c.append(f"**Bulgu.** {', '.join(f'{d:%d.%m.%Y}' for d in gunler)} tarihli tahminler bugün sonuçlandı; doğruluk " + ", ".join(f"{ad} için {y(q['dogruluk'])}" for ad, q in b.items())
                 + f" olarak hesaplandı. Aynı hisselerde \"hep yükselir\" kuralının oranı {y(ilk['hep_yukselir'])}, günlük AUC değerleri " + ", ".join(f"{ad} {s(q['auc'])}" for ad, q in b.items()) + " idi.")
    else:
        c.append("**Bulgu.** Bugün sonuçlanan tahmin olmadığı için yeni bir doğruluk bulgusu elde edilmedi.")
    if o:
        icinde, disinda = sifir_noktasi(o)
        c.append("Birikimli olarak " + ", ".join(f"{ad} {q['gun']} gün" for ad, q in o.items()) + " tamamlandı"
                 + (f"; AUC aralığı {', '.join(icinde)} için 0,50 değerini içerdi" if icinde else "") + (f"; AUC aralığı {', '.join(disinda)} için 0,50 değerini içermedi" if disinda else "")
                 + (f"; gün sayısı {YETERLI_GUN} olmadan güven aralığı yorumlanmadı" if not icinde and not disinda else "") + ".")
    en_cok = max((q["gun"] for q in o.values()), default=0)
    c += ["", f"**Sınırlılık.** Canlı dönem kısadır (en çok {en_cok} biten gün), ardışık 5 günlük pencereler örtüşür ve aynı günün hisseleri birlikte hareket eder; tek günün sonucu modeller arasında seçim yapmaya yetmez.",
          "", f"**İlgili bölüm.** {'Bulgular (canlı test), Sınırlılıklar' if b else 'Sınırlılıklar'}", ""]
    return c


def deneme_basliklari(bas, son, dizin) -> list[str]:
    c = []
    for f in sorted((dizin / "gelistirme").glob("*.md")):
        if f"{bas:%Y-%m-%d}" <= f.stem <= f"{son:%Y-%m-%d}":
            c += [f"- {f.stem}: {m}" for m in re.findall(r"^### (.+)$", f.read_text(encoding="utf-8"), re.M)]
    return c


def haftalik(gun, modeller, endeks, dizin, makale_isleri: list[str]) -> list[str]:
    """Cuma eki: bu hafta sonuçlanan tahminler ve önceki haftayla fark."""
    bas = gun - pd.Timedelta(days=int(gun.dayofweek))
    c = ["## Haftalık özet", "", f"{bas:%d.%m} - {gun:%d.%m.%Y} arasında sonuçlanan tahminler:", ""]
    satir = []
    for ad, m in modeller.items():
        t = m["sonuc"]
        t = t[t["gerceklesen_getiri"].notna()]
        bu, once = (t[(t["cikis_tarihi"] >= a) & (t["cikis_tarihi"] < a + pd.Timedelta(days=7)) & (t["cikis_tarihi"] <= gun)] for a in (bas, bas - pd.Timedelta(days=7)))
        if bu.empty:
            satir.append([ad, yok("bu hafta sonuçlanan yok"), *["yok"] * 7])
            continue
        q, e = olc(bu, endeks), olc(once, endeks) if len(once) else None
        fark = lambda k, kat: yok("önceki hafta sonuç yok") if e is None or pd.isna(e[k]) or pd.isna(q[k]) else f"{kat * (q[k] - e[k]):+.{1 if kat == 100 else 3}f}".replace(".", ",") + (" puan" if kat == 100 else "")
        satir.append([ad, q["tahmin"], y(q["dogruluk"]), fark("dogruluk", 100), y(q["hep_yukselir"]), s(q["auc"]), fark("auc", 1), f"{y(q['guclu_isabet'])} ({q['guclu']})", g(q["guclu_net"])])
    c += tablo(["Model", "Tahmin", "Doğruluk", "Önceki haftayla fark", "Hep yükselir", "Günlük AUC", "AUC farkı", "Güçlü al isabeti (sayı)", "Güçlü al getirisi, maliyet sonrası"], satir)
    return [*c, "Bu haftanın denemeleri:", "", *(deneme_basliklari(bas, gun, dizin) or ["- Kayıtlı deneme yok"]), "",
            "Makalede güncellenmesi veya gözden geçirilmesi gereken yerler:", "", *(f"- {x}" for x in makale_isleri or ["Yok"]), ""]


# --- Rapor ------------------------------------------------------------------------------------------------------------

def ogrenen_kopyalar(gun, kopyalar, modeller, endeks, kok: Path) -> list[str]:
    """Yeniden eğitilen kopyaların deneme kaydı; donmuş modelle yalnız ortak biten günlerde karşılaştırılır."""
    if not kopyalar:
        return []
    satir = []
    for ad, m in kopyalar.items():
        yol = kok / ad / "model_surumu.json"
        b = json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else {}
        t = m["sonuc"][m["sonuc"]["tahmin_tarihi"] == gun]
        x, ana = bitenler(m["sonuc"], gun), modeller.get(ad.split("/")[-1])
        dn = bitenler(ana["sonuc"], gun) if ana else x.iloc[0:0]
        ortak = set(x["tahmin_tarihi"]) & set(dn["tahmin_tarihi"])
        sonuc = ["yok"] * 5
        if ortak:
            q, r = (olc(z[z["tahmin_tarihi"].isin(ortak)], endeks) for z in (x, dn))
            sonuc = [q["gun"], y(q["dogruluk"]), y(r["dogruluk"]), s(q["auc"], 3), s(r["auc"], 3)]
        satir.append([ad, b.get("donem_basi", "yok"), b.get("egitim_son_tarih", "yok"), b.get("egitim_satir", "yok"),
                      int((t["sinyal"] == "güçlü al").sum()) if len(t) else yok("bugün kayıt yok"), *sonuc])
    return ["## Öğrenen kopyalar (deneme)", "",
            "Dondurulmuş modellerin düzenli yeniden eğitilen kopyalarıdır; onların yerine geçmez. Karşılaştırma yalnız ortak biten günlerdedir.", "",
            *tablo(["Kopya", "Dönem başı", "Eğitim sonu", "Eğitim satırı", "Güçlü al (bugün)", "Ortak biten gün", "Doğruluk", "Donmuş doğruluk", "Günlük AUC", "Donmuş AUC"], satir)]


def rapor(gun, modeller, dizinler, sorunlar, veri, endeks, kur, makro, haberler, simdi, kok: Path = kayit.IT_DIZINI, dizin: Path = DIZIN,
          referans: Path = config.REFERANS_DIZINI, commitler: list[str] | None = None, makale_degisen: list[str] = (), makale_isleri: list[str] = (),
          kopyalar: dict[str, dict] | None = None) -> str:
    """Günün raporu (markdown). Fiyat verisi rapor gününden sonrasını içeriyorsa kesilir."""
    veri = {k: d.loc[:gun] for k, d in veri.items()}
    b5, o = birikimli(gun, modeller, endeks)
    c = [f"# Akademik günlük: {gun:%d.%m.%Y}", "", *kunye(gun, modeller, dizinler, endeks, simdi), *veri_durumu(gun, modeller, dizinler, veri, endeks, makro, haberler, sorunlar, kok, referans),
         *tahminler(gun, modeller), *bugun_sonuclanan(gun, modeller, endeks), *b5, *ogrenen_kopyalar(gun, kopyalar, modeller, endeks, kok), *piyasa(gun, veri, endeks, kur, makro, referans),
         *gelistirme(gun, dizin, gunun_commitleri(gun) if commitler is None else commitler), *makale_notu(gun, modeller, o, endeks)]
    if gun.dayofweek == 4:
        c += haftalik(gun, modeller, endeks, dizin, list(makale_isleri))
    if (f := dizin / "duzeltme" / f"{gun:%Y-%m-%d}.md").exists():
        c += ["## Düzeltme notu", "", f.read_text(encoding="utf-8").strip(), ""]
    c += ["## Akademik raporda bugün değişenler", "", *(f"- {x}" for x in makale_degisen or ["Değişiklik yok"]), "",
          "Yatırım tavsiyesi değildir.", ""]
    return "\n".join(c)


def yaz(gun: pd.Timestamp, metin: str, dizin: Path = DIZIN) -> tuple[Path, str]:
    """Raporu kaydeder; o günün raporu zaten varsa dokunmaz ve var olan metni döner."""
    yol = dizin / f"{gun:%Y-%m-%d}.md"
    if yol.exists():
        return yol, yol.read_text(encoding="utf-8")
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(metin, encoding="utf-8", newline="\n")
    return yol, metin


def html_yap(metin: str) -> str:
    """Raporda kullanılan markdown'ın (başlık, liste, tablo, kalın, kod) mail için HTML karşılığı."""
    ic = lambda x: re.sub(r"`(.+?)`", r'<code style="font-size:11px">\1</code>', re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(x, quote=False)))
    c, liste, tab = [], False, None
    for x in [*metin.splitlines(), ""]:
        if liste and not x.startswith("- "):
            c.append("</ul>"); liste = False
        if tab is not None and not x.startswith("|"):
            c.append("</table>"); tab = None
        if x.startswith("|"):
            if set(x) <= set("|- "):
                continue
            if tab is None:
                c.append('<table style="border-collapse:collapse;font-size:12px;margin:6px 0 12px">')
            t = "th" if tab is None else "td"
            c.append("<tr>" + "".join(f'<{t} style="padding:5px 8px;border-bottom:1px solid #ddd;text-align:left;vertical-align:top">{ic(h.strip())}</{t}>' for h in x.strip("|").split("|")) + "</tr>")
            tab = True
        elif x.startswith("- "):
            if not liste:
                c.append("<ul>"); liste = True
            c.append(f"<li>{ic(x[2:])}</li>")
        elif m := re.match(r"(#+) (.+)", x):
            b = {1: 20, 2: 16}.get(len(m[1]), 14)
            c.append(f'<div style="font-size:{b}px;font-weight:bold;margin:{b}px 0 6px">{ic(m[2])}</div>')
        elif x.strip():
            c.append(f'<p style="margin:6px 0">{ic(x)}</p>')
    return '<div style="font-family:Arial,sans-serif;font-size:13px;color:#222">' + "\n".join(c) + "</div>"
