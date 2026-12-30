"""Öğrenen kopyalar: v1-v4'ün düzenli yeniden eğitilen kopyaları (deneme; dondurulmuş modellerin yerine geçmez).

Dört sıklık grubu vardır (günlük, haftalık, iki haftalık, aylık) ve gruplar birbirini görmez. Her grupta:
  1. Zamanı gelen modeller, sonucu dönem başından ÖNCE belli olmuş satırlarla yeniden eğitilir.
  2. Ağırlıksız eğitilen "ders" modelleri tahmin yapar; her bilgi alanının (teknik, mum, formasyon, haber, bilanço)
     tahmine katkısı kaydedilir. Sonuç belli olunca ders yalnız o alanı kullanan kopyalara ağırlık olarak döner.
  3. Kopyaların tahminleri kendi parmak izi zincirlerine yazılır: ileri_test/<sıklık>/<model>/

Özellikler tam hassasiyette (float64) saklanır; float32 tahminleri birkaç puan değiştirebiliyor.
Model dosyası saklanmaz: eğitim satırları bir kez yazılır ve değişmez (taban + yeni), bu yüzden aynı dönemin modeli
her akşam aynı çıkar. Parmak izi egitimler.csv'de tutulur; farklı çıkarsa uyarı verilir.

  python -m src.ileri_test.ogrenen             # v1-v4 o günü kaydettiyse kopyaları eğit, tahmin et, kaydet
  python -m src.ileri_test.ogrenen --yerel     # aynı iş, commit ve buluta yazma yok
"""

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")   # modeller süreçlere dağıtılır; her biri tek iş parçacığı

import argparse
import hashlib
import io
import json
import logging
import subprocess
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from src import bulut, config
from src.data import cache
from src.features.formasyon import FORMASYON_OZELLIKLERI
from src.features.haber import HABER_OZELLIKLERI
from src.features.mum import MUM_OZELLIKLERI
from src.features.temel import OZELLIKLER as TEMEL_OZELLIKLERI
from src.ileri_test import kayit, v2, v3, v4
from src.models import predict, train

log = logging.getLogger("ileri_test")
SIKLIKLAR = ["gunluk", "haftalik", "iki_haftalik", "aylik"]
OZ = {"v1": list(v2.HISSE_OZELLIKLERI), "v2": list(v2.OZELLIKLER), "v3": list(v3.OZELLIKLER), "v4": list(v4.OZELLIKLER)}
ALAN = {"teknik": OZ["v1"], "mum": list(MUM_OZELLIKLERI), "formasyon": list(FORMASYON_OZELLIKLERI),
        "haber": list(HABER_OZELLIKLERI), "bilanco": list(TEMEL_OZELLIKLERI)}
GORUR = {m: [a for a, o in ALAN.items() if set(o) <= set(oz)] for m, oz in OZ.items()}
HEDEF = ["hedef_yon", "hedef_getiri", "hedef_bitis_yon"]
HAFTA_BASI = pd.Timestamp("2020-12-28")
DIZIN = config.VERI_DIZINI / "ogrenen"
UYARI = "ogrenen_uyari.json"  # son akşamın eğitim uyarıları (durum maili için)
YENI = "yeni.parquet"    # taban: geçmiş satırlar + geçmiş ders ağırlıkları; yeni: canlıda tamamlanan satırlar
EN_AZ_OZEL = 750
_T: pd.DataFrame | None = None


# --- Dönem ------------------------------------------------------------------------------------------------------------

def donem_no(gunler: pd.DatetimeIndex, siklik: str) -> np.ndarray:
    hafta = (gunler - HAFTA_BASI).days // 7
    return np.asarray({"aylik": gunler.year * 12 + gunler.month, "iki_haftalik": hafta // 2, "haftalik": hafta,
                       "gunluk": np.arange(len(gunler))}[siklik])


def donem_basi(takvim: pd.DatetimeIndex, gun: pd.Timestamp, siklik: str, geri: int = 0) -> pd.Timestamp:
    """Günün bulunduğu dönemin ilk işlem günü; geri=1 bir önceki dönem."""
    g = takvim[takvim <= gun]
    no = donem_no(g, siklik)
    basliklar = pd.Series(g).groupby(no).min()
    return basliklar.iloc[-1 - geri]


# --- Dersler ----------------------------------------------------------------------------------------------------------

def pay(d: pd.DataFrame) -> pd.DataFrame:
    """Tahmini verilen yöne iten alanların payları (toplam 1; iten yoksa hepsi 0)."""
    it = d[list(ALAN)].mul(np.where(d["p"] > 0.5, 1, -1), axis=0).clip(lower=0)
    top = it.sum(axis=1)
    return it.div(top.where(top > 0), axis=0).fillna(0.0)


def dersler(tahmin: dict[str, pd.DataFrame], hedef: pd.DataFrame) -> pd.DataFrame:
    """Alıcı modellerin satır ağırlıkları: 1 + alanındaki yanlış payı + 0,5 x alanındaki doğru payı (dört kopyanın ortalaması).

    Ortalama hisse de aynı yöne gittiyse sonuç piyasaya aittir; ders sayılmaz."""
    ix = tahmin["v1"].index
    h = hedef.loc[ix, ["hedef_yon", "hedef_getiri"]]
    piyasa = h.groupby(level="tarih")["hedef_getiri"].transform("mean")
    hisseye = ~((piyasa > 0) == (h["hedef_getiri"] > 0))
    yanlis = dogru_ = 0.0
    for d in tahmin.values():
        q, dogru = pay(d.loc[ix]), (d.loc[ix, "p"] > 0.5) == (h["hedef_yon"] > 0)
        yanlis = yanlis + q.mul(~dogru & hisseye, axis=0) / len(tahmin)
        dogru_ = dogru_ + q.mul(dogru & hisseye, axis=0) / len(tahmin)
    return pd.DataFrame({m: 1 + yanlis[a].sum(axis=1) + 0.5 * dogru_[a].sum(axis=1) for m, a in GORUR.items()})


def ders_yolu(kok: Path, siklik: str, gun: pd.Timestamp) -> Path:
    return kok / siklik / "ders" / f"{gun:%Y-%m-%d}.csv"


def ders_agirliklari(kok: Path, siklik: str, satirlar: pd.DataFrame) -> pd.DataFrame:
    """Canlı dönemin ders kayıtlarından ağırlıklar; yalnız sonucu belli olan satırlar."""
    parca = []
    for f in sorted((kok / siklik / "ders").glob("*.csv")):
        d = pd.read_csv(f).assign(tarih=pd.Timestamp(f.stem)).set_index(["tarih", "kod"])
        d = d[d.index.isin(satirlar.index)]
        t = {m: x.drop(columns="model") for m, x in d.groupby("model")}
        if set(t) == set(OZ):
            parca.append(dersler(t, satirlar))
    return pd.concat(parca) if parca else pd.DataFrame(columns=list(OZ), dtype=float)


# --- Eğitim -----------------------------------------------------------------------------------------------------------

def egit(e: pd.DataFrame, oz: list[str], w: np.ndarray | None = None) -> dict:
    """train.ince_ayar_modelleri ile aynı düzen; ek olarak satır ağırlığı alır."""
    ayar = {**train.LGBM_AYARLARI, "n_jobs": 1}
    X, y = e[oz], e["hedef_yon"]
    ortak = lgb.LGBMClassifier(**ayar).fit(X, y, sample_weight=w)
    ozel = {}
    for k, i in pd.Series(np.arange(len(e))).groupby(np.asarray(e.index.get_level_values("kod"))):
        if len(i) >= EN_AZ_OZEL:
            m = lgb.LGBMClassifier(**{**ayar, "n_estimators": 40, "learning_rate": 0.01, "min_child_samples": 100})
            ozel[k] = m.fit(X.iloc[i.values], y.iloc[i.values], sample_weight=None if w is None else w[i.values], init_model=ortak.booster_)
    return {"ortak": ortak, "ozel": ozel, "ozellikler": oz}


def parmak_izi(model: dict) -> str:
    h = hashlib.sha256(model["ortak"].booster_.model_to_string().encode())
    for k in sorted(model["ozel"]):
        h.update(f"{k}\n{model['ozel'][k].booster_.model_to_string()}".encode())
    return h.hexdigest()


def katki(model: dict, te: pd.DataFrame) -> pd.DataFrame:
    """Tahmin ve her alanın log-olasılık katkısı."""
    oz, kod = model["ozellikler"], te.index.get_level_values("kod")
    K = np.empty((len(te), len(oz) + 1))
    for k in kod.unique():
        i = np.asarray(kod == k)
        K[i] = model["ozel"].get(k, model["ortak"]).booster_.predict(te.loc[i, oz], pred_contrib=True)
    d = pd.DataFrame({a: K[:, [oz.index(x) for x in o]].sum(1) if set(o) <= set(oz) else 0.0 for a, o in ALAN.items()}, index=te.index)
    d.insert(0, "p", 1 / (1 + np.exp(-K.sum(1))))
    return d


def egitim_satirlari(t: pd.DataFrame, m: str, bas: pd.Timestamp) -> pd.DataFrame:
    """Yalnız sonucu dönem başından önce belli olmuş satırlar."""
    e = t[(t["hedef_bitis_yon"] < bas) & t["hedef_yon"].notna()]
    return e[e.index.get_level_values("tarih") >= pd.Timestamp(v3.ILK_EGITIM)] if m in ("v3", "v4") else e


def sorun(tahmin: pd.DataFrame, beklenen: int, satir: int, en_az_satir: int) -> str:
    """Yeni eğitilen modelin tahmini kullanılabilir mi? Boş metin: evet."""
    p = tahmin["yukselis_olasiligi"]
    if satir < en_az_satir:
        return f"eğitim satırı az ({satir})"
    if len(p) != beklenen or not np.isfinite(p).all():
        return "eksik ya da boş tahmin var"
    if p.std() < 0.005 or not 0.2 < p.mean() < 0.8:
        return f"tahmin dağılımı olağan dışı (ortalama {p.mean():.2f}, sapma {p.std():.3f})"
    return ""


def _yukle(t: pd.DataFrame) -> None:
    global _T
    _T = t


def _is(kol: str, s: str, m: str, bas: pd.Timestamp, te: pd.DataFrame) -> tuple:
    e = egitim_satirlari(_T, m, bas)
    w = e[f"w_{s}_{m}"].to_numpy() if kol == "kopya" else None
    model = egit(e, OZ[m], w)
    son = e.index.get_level_values("tarih").max()
    if kol == "ders":
        return kol, s, m, bas, len(e), son, "", katki(model, te)
    with v2._ozellik_seti(OZ[m]):
        p = train.ince_ayar_tahmin(model["ortak"], model["ozel"], te)
    return kol, s, m, bas, len(e), son, parmak_izi(model), pd.DataFrame({"p": p, "ozel": [k in model["ozel"] for k in te.index.get_level_values("kod")]}, index=te.index)


def calistir(t: pd.DataFrame, isler: list[tuple], isci: int | None = None) -> list[tuple]:
    isci = isci or min(4, os.cpu_count() or 1)
    if isci == 1:
        _yukle(t)
        return [_is(*x) for x in isler]
    with ProcessPoolExecutor(isci, initializer=_yukle, initargs=(t,)) as h:
        return [f.result() for f in [h.submit(_is, *x) for x in isler]]


# --- Veri -------------------------------------------------------------------------------------------------------------

def yeni_satirlar(canli: pd.DataFrame, taban: pd.DataFrame, eski: pd.DataFrame | None) -> pd.DataFrame:
    """Tabandan sonra tamamlanan satırlar. Bir kez yazılan satır, fiyat kaynağı geçmişi değiştirse de değişmez."""
    sut = [*OZ["v4"], *HEDEF]
    kodlar = taban.index.get_level_values("kod").unique()
    y = canli[canli["hedef_yon"].notna() & canli["getiri_60"].notna()][sut]
    y = y[(y.index.get_level_values("tarih") > taban.index.get_level_values("tarih").max()) & y.index.get_level_values("kod").isin(kodlar)]
    if eski is not None:
        y = pd.concat([eski, y[~y.index.isin(eski.index)]])
    return y.sort_index()


def egitim_tablosu(taban: pd.DataFrame, yeni: pd.DataFrame, kok: Path) -> pd.DataFrame:
    """Taban + yeni satırlar; canlı derslerin ağırlıkları eklenmiş (dersi olmayan satır 1)."""
    y = yeni.copy()
    for s in SIKLIKLAR:
        w = ders_agirliklari(kok, s, yeni)
        for m in OZ:
            y[f"w_{s}_{m}"] = w[m].reindex(y.index).fillna(1.0) if len(w) else 1.0
    return pd.concat([taban, y[taban.columns]]).sort_index()


def _kova():
    return bulut.istemci(yazma=True).storage.from_(bulut.KOVA)


def taban_al(dizin: Path = DIZIN, kok: Path = kayit.IT_DIZINI) -> pd.DataFrame:
    """Taban parçaları (bulutun tek dosya sınırı 50 MB); eksik parça buluttan gelir. Parmak izleri depodakiyle aynı olmalı."""
    parca = []
    for ad, beklenen in json.loads((kok / "ogrenen_taban.json").read_text(encoding="utf-8"))["dosyalar"].items():
        yol = dizin / ad
        if not yol.exists() or kayit.dosya_hash(yol) != beklenen:
            dizin.mkdir(parents=True, exist_ok=True)
            yol.write_bytes(bulut._yeniden_dene(lambda: _kova().download(f"ogrenen/{ad}"), ad))
            if kayit.dosya_hash(yol) != beklenen:
                raise RuntimeError(f"{ad}: eğitim tabanının parmak izi depodakiyle uyuşmuyor.")
        parca.append(pd.read_parquet(yol))
    return pd.concat(parca)


def yeni_oku() -> pd.DataFrame | None:
    """Buluttaki tamamlanmış satırlar. İlk çalışmada dosya yoktur; başka hata çalışmayı durdurur (boş sayılıp üzerine yazılmasın)."""
    kova = _kova()
    if not any(x["name"] == YENI for x in kova.list("ogrenen")):
        return None
    return pd.read_parquet(io.BytesIO(bulut._yeniden_dene(lambda: kova.download(f"ogrenen/{YENI}"), YENI)))


def yeni_yaz(y: pd.DataFrame) -> None:
    b = io.BytesIO()
    y.to_parquet(b)
    bulut._yeniden_dene(lambda: _kova().upload(f"ogrenen/{YENI}", b.getvalue(), {"content-type": "application/octet-stream", "upsert": "true"}), YENI)


def canli_tablo(veri, endeks, kur) -> pd.DataFrame:
    return v4.tablo_olustur(veri, endeks, kur, cache.oku("evds", "makro"), v3.canli_haberler(v3.GECMIS), v3.GECMIS_BASI)


# --- Günlük akış ------------------------------------------------------------------------------------------------------

def gun_satirlari(canli: pd.DataFrame, gun: pd.Timestamp) -> pd.DataFrame:
    g = canli.xs(gun, level="tarih", drop_level=False)
    return g.loc[g["getiri_60"].notna(), OZ["v4"]]


def ders_yaz(sonuclar: list[tuple], gun: pd.Timestamp, kok: Path) -> None:
    """Bir sıklığın dört ders modelinin o günkü tahmini ve alan katkıları. Var olan dosya değişmez."""
    for s in {x[1] for x in sonuclar if x[0] == "ders"}:
        yol = ders_yolu(kok, s, gun)
        d = pd.concat([x[7].loc[[gun]].droplevel("tarih").assign(model=x[2]) for x in sonuclar if x[0] == "ders" and x[1] == s and gun in x[7].index.get_level_values("tarih")])
        if not yol.exists() and set(d["model"]) == set(OZ):
            yol.parent.mkdir(parents=True, exist_ok=True)
            d.reset_index()[["model", "kod", "p", *ALAN]].to_csv(yol, index=False, float_format="%.5f", lineterminator="\n")


def _egitim_yaz(dizin: Path, s: str, m: str, bas, satir: int, son, iz: str, w_ort: float) -> str:
    """Eğitim geçmişine ekler; aynı dönemin modeli daha önce farklı çıktıysa uyarı metni döner."""
    yol = dizin / "egitimler.csv"
    e = pd.read_csv(yol, dtype=str) if yol.exists() else pd.DataFrame(columns=["donem_basi", "sha256"])
    ayni = e[e["donem_basi"] == f"{bas:%Y-%m-%d}"]
    uyari = f"{s}/{m}: {bas:%d.%m.%Y} döneminin modeli öncekinden farklı çıktı" if len(ayni) and iz not in set(ayni["sha256"]) else ""
    if iz not in set(ayni["sha256"]):
        pd.DataFrame([{"donem_basi": f"{bas:%Y-%m-%d}", "egitim_son_tarih": f"{son:%Y-%m-%d}", "egitim_satir": satir, "ort_agirlik": round(w_ort, 4), "sha256": iz}]).to_csv(
            yol, mode="a", header=not yol.exists(), index=False, lineterminator="\n")
    (dizin / "model_surumu.json").write_text(json.dumps(
        {"surum": f"{s}/{m}", "donem_basi": f"{bas:%Y-%m-%d}", "egitim_son_tarih": f"{son:%Y-%m-%d}", "egitim_satir": satir, "sha256": iz,
         "ozellikler": OZ[m], "guclu_sinyal_esigi": predict.GUVEN_ESIGI}, ensure_ascii=False, indent=2), encoding="utf-8")
    return uyari


def gun_isle(gun: pd.Timestamp, t: pd.DataFrame, bugun: pd.DataFrame, takvim: pd.DatetimeIndex, kapanis: pd.Series,
             kok: Path = kayit.IT_DIZINI, simdi: pd.Timestamp | None = None, isci: int | None = None) -> list[str]:
    """Eksik kopyaları ve dersleri üretip kaydeder. Dönen: sorunlar."""
    simdi = simdi or pd.Timestamp.now(tz=config.SAAT_DILIMI)
    kodlar = t.index.get_level_values("kod").unique()
    ders_te = bugun[bugun.index.get_level_values("kod").isin(kodlar)]
    eksik = [(s, m) for s in SIKLIKLAR for m in OZ
             if not len(z := kayit.zinciri_oku(kok / s / m)) or z["tarih"].iloc[-1] < f"{gun:%Y-%m-%d}"]
    isler = [("kopya", s, m, donem_basi(takvim, gun, s), bugun) for s, m in eksik]
    isler += [("ders", s, m, donem_basi(takvim, gun, s), ders_te) for s in SIKLIKLAR if not ders_yolu(kok, s, gun).exists() for m in OZ]
    if not isler:
        return []
    sonuclar, sorunlar = calistir(t, isler, isci), []
    for geri in (0, 1):      # denetimden geçmeyen kopya için bir önceki dönemin modeli kullanılır
        yeniden = []
        for kol, s, m, bas, satir, son, iz, p in sonuclar:
            if kol != "kopya":
                continue
            dizin = kok / s / m
            c = p.droplevel("tarih")
            cikti = pd.DataFrame({"kod": c.index, "yukselis_olasiligi": c["p"].values,
                                  "sinyal": np.where(c["p"] > predict.GUVEN_ESIGI, "güçlü al", np.where(c["p"] > 0.5, "zayıf al", "al değil")),
                                  "kapanis": kapanis.reindex(c.index).values, "hisseye_ozel_model": c["ozel"].values}).sort_values("kod").reset_index(drop=True)
            if neden := sorun(cikti, len(bugun), satir, 100_000 if len(t) > 100_000 else 1):
                sorunlar.append(f"{s}/{m}: {bas:%d.%m.%Y} dönemi modeli kullanılmadı ({neden})")
                yeniden.append(("kopya", s, m, donem_basi(takvim, gun, s, 1), bugun))
                continue
            kayit.tahmin_kaydet(cikti, gun, f"{s}/{m} {bas:%Y-%m-%d}", simdi=simdi, dizin=dizin)
            w = egitim_satirlari(t, m, bas)[f"w_{s}_{m}"].mean()
            if u := _egitim_yaz(dizin, s, m, bas, satir, son, iz, float(w)):
                sorunlar.append(u)
        if geri == 0:
            ders_yaz(sonuclar, gun, kok)
        if not yeniden or geri:
            break
        sonuclar = calistir(t, yeniden, isci)
    return sorunlar


def uyari_yaz(gun: pd.Timestamp, sorunlar: list[str], kok: Path = kayit.IT_DIZINI) -> None:
    """O akşamın uyarıları; durum maili buradan okur. Aynı gün yeniden çalışırsa öncekiler korunur."""
    yol, g = kok / UYARI, f"{gun:%Y-%m-%d}"
    eski = json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else {}
    hepsi = list(dict.fromkeys([*(eski["uyarilar"] if eski.get("gun") == g else []), *sorunlar]))
    yol.write_text(json.dumps({"gun": g, "uyarilar": hepsi}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def _commit(gun: pd.Timestamp) -> None:
    yollar = [f"ileri_test/{s}" for s in [*SIKLIKLAR, UYARI] if (config.KOK_DIZIN / "ileri_test" / s).exists()]
    for k in (["add", "--", *yollar], ["commit", "-m", f"İleri test: {gun:%Y-%m-%d} öğrenen kopyalar", "--", *yollar],
              ["pull", "--rebase", "--autostash", "origin", "main"], ["push", "origin", "HEAD"]):
        s = subprocess.run(["git", *k], cwd=config.KOK_DIZIN, capture_output=True, text=True, encoding="utf-8", timeout=180)
        if s.returncode:
            raise RuntimeError(f"git {k[0]}: {(s.stdout + s.stderr).strip()[:200]}")


def gunluk(yerel: bool = False, kok: Path = kayit.IT_DIZINI) -> None:
    z = [kayit.zinciri_oku(d) for d in (kok, v2.DIZIN, v3.DIZIN, v4.DIZIN)]
    gun = min(pd.Timestamp(x["tarih"].iloc[-1]) for x in z)
    if len({x["tarih"].iloc[-1] for x in z}) > 1:
        log.info("Öğrenen kopyalar bekliyor: v1-v4 aynı günü henüz kaydetmedi.")
        return
    simdi = pd.Timestamp.now(tz=config.SAAT_DILIMI)
    if simdi > kayit.son_gecerli_zaman(gun):
        log.info("%s için kayıt süresi doldu; kopyalar geriye dönük tahmin yazmaz.", gun.date())
        return
    if all(len(x := kayit.zinciri_oku(kok / s / m)) and x["tarih"].iloc[-1] >= f"{gun:%Y-%m-%d}" for s in SIKLIKLAR for m in OZ) \
            and all(ders_yolu(kok, s, gun).exists() for s in SIKLIKLAR):
        log.info("%s: öğrenen kopyalar zaten kayıtlı.", gun.date())
        return
    from src.models import deney
    veri, endeks, kur, _ = deney.onbellekten_veri()
    if endeks.index[-1] != gun:
        raise RuntimeError(f"Fiyat verisi {endeks.index[-1].date()} gününde, kayıtlar {gun.date()} gününde.")
    veri = {s: df for s, df in veri.items() if df.index[-1] == gun}
    canli, taban = canli_tablo(veri, endeks, kur), taban_al(kok=kok)
    eski = yeni_oku()
    yeni = yeni_satirlar(canli, taban, eski)
    if not yerel and (eski is None or len(yeni) > len(eski)):
        yeni_yaz(yeni)
    kapanis = pd.Series({s.replace(".IS", ""): df["kapanis"].iloc[-1] for s, df in veri.items()})
    sorunlar = gun_isle(gun, egitim_tablosu(taban, yeni, kok), gun_satirlari(canli, gun), endeks.index, kapanis, kok, simdi)
    for x in sorunlar:
        log.warning("%s", x)
    uyari_yaz(gun, sorunlar, kok)
    log.info("%s: öğrenen kopyalar kaydedildi (%d yeni eğitim satırı).", gun.date(), len(yeni))
    if not yerel:
        _commit(gun)


def main() -> None:
    ayr = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ayr.add_argument("--yerel", action="store_true", help="commit ve buluta yazma yok")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    gunluk(ayr.parse_args().yerel)


if __name__ == "__main__":
    main()
