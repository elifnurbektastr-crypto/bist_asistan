"""Serbest metinli KAP haberlerine dil modeli etiketi (yalnız gösterim için; tahmin modelleri bu etiketi KULLANMAZ).

Kural etiketi verilemeyen ("model gerekir") bildirimler, dondurulmuş KAP duygu etiketleyicisi v3'ün model katmanıyla
(BİLGE-9B, yerel ekran kartında) etiketlenir. Bulutta ekran kartı olmadığı için bu iş yalnız yerel bilgisayarda,
admin sayfasındaki düğmeyle çalışır.

  1. Etiketi olmayan bildirimlerin metni KAP'tan indirilir (istekler arası 3-5 sn).
  2. Önce dondurulmuş kurallar denenir; kural yoksa metin dil modeline gider.
  3. Sonuç data/kap_dm/dil_etiketleri.parquet → Supabase. Bildirim metni SAKLANMAZ (geçici dosya iş bitince silinir).

v3 ileri test modeli yalnız kap.py'deki kural etiketlerini okur; bu dosya ayrı tutulur, böylece ileri test etkilenmez.
Kullanım: python -m src.data.kap_dil --kaydet   (deneme: --yerel ile buluta bağlanmaz)
"""

import argparse
import json
import logging
import subprocess
from pathlib import Path

import httpx
import pandas as pd

from src import config
from src.data import cache, kap, kap_metin

log = logging.getLogger(__name__)
KLASOR, DOSYA = "kap_dm", "dil_etiketleri"
SUTUNLAR = ["kap_no", "etiket", "kaynak", "p_olumlu", "p_olumsuz", "p_notr", "uc_sira_ayni", "surum", "zaman"]
ETIKETLEYICI = Path.home() / "projeler" / "kap_duygu_deneme" / "v3"
BILGE_PYTHON = Path.home() / "projeler" / "bilge" / "venv_donustur" / "Scripts" / "python.exe"
EN_COK = 60   # bir çalışmada en çok bu kadar bildirim (KAP'a yük bindirmemek için)


def oku() -> pd.DataFrame | None:
    return cache.oku(DOSYA, KLASOR)


def bekleyenler(haber: pd.DataFrame | None, etiketler: pd.DataFrame | None) -> pd.DataFrame:
    """Kural etiketi olmayan ve henüz dil modeli etiketi de almamış bildirimler (bildirim başına bir satır, yeniden eskiye)."""
    if haber is None or haber.empty:
        return pd.DataFrame(columns=["kap_no", "tur", "baslik", "zaman"])
    t = haber[haber["durum"] == "model gerekir"]
    if etiketler is not None and len(etiketler):
        t = t[~t["kap_no"].isin(etiketler["kap_no"])]
    return t.sort_values("zaman", ascending=False).drop_duplicates("kap_no")[["kap_no", "tur", "baslik", "zaman"]]


def gosterim_etiketi(haber: pd.DataFrame, etiketler: pd.DataFrame | None) -> pd.DataFrame:
    """Haberlere 'goster' (olumlu/olumsuz/nötr/bekliyor) ve 'kaynak' (kural/dil modeli) sütunlarını ekler."""
    t = haber.copy()
    t["goster"], t["kaynak"] = t["etiket"], "kural"
    if etiketler is not None and len(etiketler):
        dm = etiketler.drop_duplicates("kap_no", keep="last").set_index("kap_no")
        m = (t["etiket"] == "") & t["kap_no"].isin(dm.index)
        t.loc[m, "goster"] = t.loc[m, "kap_no"].map(dm["etiket"])
        t.loc[m, "kaynak"] = t.loc[m, "kap_no"].map(dm["kaynak"])
    t.loc[t["goster"] == "", "goster"] = "bekliyor"
    t.loc[t["goster"] == "bekliyor", "kaynak"] = ""
    return t


def metin_hazirla(tur: str, baslik: str, html: str) -> tuple[str, str | None]:
    """v3 etiketleyicisinin beklediği tam metin ve (finansal raporda) özet satırı."""
    tam = kap_metin.form_alanlarini_at(kap_metin.html_metin(html), baslik)
    ozet = None
    if tur == "finansal rapor":
        try:
            o = kap_metin.ozet_cikar(html)
            ozet = kap_metin.ozet_satiri(o) if o else None
        except (TypeError, ValueError, AttributeError):
            ozet = None
    return tam, ozet


def calistir(haber: pd.DataFrame | None, eski: pd.DataFrame | None, yavas: kap.Yavas, simdi: pd.Timestamp,
             en_cok: int = EN_COK) -> pd.DataFrame:
    bekleyen = bekleyenler(haber, eski).head(en_cok)
    yeni, model_icin = [], []
    for r in bekleyen.itertuples():
        try:
            html = kap.govde_bul(yavas.istek("GET", f"/Bildirim/{r.kap_no}").text, r.kap_no)
        except httpx.HTTPError as h:
            log.warning("KAP %s alınamadı (%s); kalanlar sonraki çalışmaya", r.kap_no, type(h).__name__)
            break
        if not html:
            log.warning("KAP %s: bildirim gövdesi bulunamadı", r.kap_no)
            continue
        k = kap.etiketle(r.tur, r.baslik, html)
        if k:
            yeni.append({"kap_no": r.kap_no, "etiket": k[0], "kaynak": "kural"})
        else:
            tam, ozet = metin_hazirla(r.tur, r.baslik, html)
            model_icin.append({"kap_no": int(r.kap_no), "baslik": r.baslik, "tam": tam, "ozet": ozet})
    log.info("%d bildirim bekliyordu: %d kuralla, %d dil modeliyle etiketlenecek", len(bekleyen), len(yeni), len(model_icin))
    if model_icin:
        yeni += dil_modeli(model_icin)
    if not yeni:
        return eski if eski is not None else pd.DataFrame(columns=SUTUNLAR)
    y = pd.DataFrame(yeni).assign(zaman=simdi).reindex(columns=SUTUNLAR)
    t = pd.concat([eski, y], ignore_index=True) if eski is not None and len(eski) else y
    return t.drop_duplicates("kap_no", keep="last").astype({"kap_no": "int64"}).reset_index(drop=True)


def dil_modeli(maddeler: list[dict]) -> list[dict]:
    """Dondurulmuş v3 model katmanını ayrı süreçte çalıştırır (ekran kartı sıcaklık nöbetçisiyle). Geçici metin dosyası silinir."""
    if not (ETIKETLEYICI / "etiketle_canli.py").exists() or not BILGE_PYTHON.exists():
        raise RuntimeError("Dil modeli bu bilgisayarda bulunamadı (BİLGE ve KAP duygu v3 klasörleri gerekir).")
    gecici = config.VERI_DIZINI / KLASOR / "_gecici"
    gecici.mkdir(parents=True, exist_ok=True)
    giris, cikis = gecici / "girdi.jsonl", gecici / "cikti.jsonl"
    try:
        with open(giris, "w", encoding="utf-8") as f:
            for m in maddeler:
                f.write(json.dumps(m, ensure_ascii=False) + "\n")
        s = subprocess.run([str(BILGE_PYTHON), "nobetci.py", "etiketle_canli.py", str(giris), str(cikis)],
                           cwd=ETIKETLEYICI, capture_output=True, text=True, encoding="utf-8", errors="replace")
        log.info("dil modeli: %s", (s.stdout + s.stderr).strip()[-400:])
        if s.returncode != 0 or not cikis.exists():
            raise RuntimeError(f"Dil modeli çalışmadı (çıkış kodu {s.returncode}).")
        sonuc = []
        for r in map(json.loads, open(cikis, encoding="utf-8")):
            p = r["p"]
            sonuc.append({"kap_no": r["kap_no"], "etiket": max(p, key=p.get), "kaynak": "dil modeli",
                          "p_olumlu": round(p["olumlu"], 4), "p_olumsuz": round(p["olumsuz"], 4), "p_notr": round(p["nötr"], 4),
                          "uc_sira_ayni": r["ayni"], "surum": r["surum"]})
        return sonuc
    finally:
        for d in (giris, cikis):
            d.unlink(missing_ok=True)


def main() -> None:
    ayr = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ayr.add_argument("--kaydet", action="store_true", help="etiketleri kaydet ve buluta yükle")
    ayr.add_argument("--yerel", action="store_true", help="buluta bağlanma (deneme)")
    arg = ayr.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    from src import bulut
    bulutlu = not arg.yerel and bool(bulut.ayarlar()["secret"])
    if bulutlu:
        bulut.indir(klasorler=[kap.KLASOR, KLASOR])
    simdi = pd.Timestamp.now(tz=config.SAAT_DILIMI).tz_localize(None).floor("s")
    t = calistir(kap.oku(), oku(), kap.Yavas(), simdi)
    log.info("Dil modeli etiketleri: %d bildirim · %s", len(t), t["etiket"].value_counts().to_dict() if len(t) else {})
    if arg.kaydet and len(t):
        cache.yaz(t, DOSYA, KLASOR)
        if bulutlu:
            bulut.yukle(klasorler=[KLASOR])


if __name__ == "__main__":
    main()
