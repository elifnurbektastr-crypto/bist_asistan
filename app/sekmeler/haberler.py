"""KAP haberleri sekmesi: BIST 100 bildirimleri, kural ya da dil modeli etiketi ve KAP bağlantısı."""

import pandas as pd
import streamlit as st

from app import ortak
from src.data import kap, kap_dil

ETIKETLER = ["olumlu", "olumsuz", "nötr"]


def goster() -> None:
    t = kap.oku()
    if t is None or t.empty:
        st.info("KAP haberleri henüz toplanmadı.")
        return
    t = kap_dil.gosterim_etiketi(t, kap_dil.oku())
    bekleyen = t.loc[t["goster"] == "bekliyor", "kap_no"].nunique()
    t = t[t["goster"] != "bekliyor"]            # etiketi henüz verilmemiş haber listede görünmez
    c1, c2, c3 = st.columns([2, 2, 1])
    kodlar = c1.multiselect("Hisse", sorted(t["kod"].unique()), placeholder="Tümü", key="kap_kod")
    etiketler = c2.multiselect("Etiket", ETIKETLER, placeholder="Tümü", key="kap_etiket")
    rutin = c3.toggle("Rutinleri göster", False, key="kap_rutin", help="Genel kurul, faaliyet raporu, pay geri alımı gibi düzenli bildirimler")
    if kodlar:
        t = t[t["kod"].isin(kodlar)]
    if etiketler:
        t = t[t["goster"].isin(etiketler)]
    if not rutin:
        t = t[t["durum"] != kap.RUTIN]
    g = pd.DataFrame({"Zaman": t["zaman"], "Hisse": t["kod"], "Etiket": t["goster"], "Tür": t["tur"],
                      "Özet": t["ozet"].where(t["ozet"] != "", t["baslik"]), "KAP": kap.KOK_URL + "/Bildirim/" + t["kap_no"].astype(str)})
    st.dataframe(g.head(300), width="stretch", hide_index=True, height=520, column_config={
        "Zaman": st.column_config.DatetimeColumn(format="DD.MM.YYYY HH:mm"),
        "Özet": st.column_config.TextColumn(width="large"), "KAP": st.column_config.LinkColumn(display_text="Aç ↗")})
    st.caption("Kaynak: KAP (kap.org.tr). Kâr payı, finansal rapor, ihale, sermaye artırımı ve kredi notu bildirimlerini sabit "
               "kurallar etiketler. Serbest metinli bildirimleri (çoğunlukla özel durum açıklamaları) Türkçe bir dil modeli okuyup "
               "etiketler; hatalı olabilir. Tahmin modellerinden yalnız v3 haberleri kullanır, o da yalnız kural etiketlerini. Yatırım tavsiyesi değildir.")
    if bekleyen:
        st.caption(f"{bekleyen} yeni haber etiketlenince listeye eklenecek.")
    ortak.geri_bildirim("KAP Haberleri")
