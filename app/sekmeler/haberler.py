"""KAP haberleri sekmesi: BIST 100 bildirimleri, kural tabanlı etiket ve KAP bağlantısı."""

import pandas as pd
import streamlit as st

from app import ortak
from src.data import kap

ISARET = {"olumlu": "🟢 olumlu", "olumsuz": "🔴 olumsuz", "nötr": "⚪ nötr", "": "– etiketsiz"}


def goster() -> None:
    t = kap.oku()
    if t is None or t.empty:
        st.info("KAP haberleri henüz toplanmadı.", icon="ℹ️")
        return
    c1, c2, c3 = st.columns([2, 2, 1])
    kodlar = c1.multiselect("Hisse", sorted(t["kod"].unique()), placeholder="Tümü", key="kap_kod")
    etiketler = c2.multiselect("Etiket", list(ISARET), format_func=ISARET.get, placeholder="Tümü", key="kap_etiket")
    rutin = c3.toggle("Rutinleri göster", False, key="kap_rutin", help="Genel kurul, faaliyet raporu, pay geri alımı gibi düzenli bildirimler")
    if kodlar:
        t = t[t["kod"].isin(kodlar)]
    if etiketler:
        t = t[t["etiket"].isin(etiketler)]
    if not rutin:
        t = t[t["durum"] != kap.RUTIN]
    g = pd.DataFrame({"Zaman": t["zaman"], "Hisse": t["kod"], "Etiket": t["etiket"].map(ISARET), "Tür": t["tur"],
                      "Özet": t["ozet"].where(t["ozet"] != "", t["baslik"]), "KAP": kap.KOK_URL + "/Bildirim/" + t["kap_no"].astype(str)})
    st.dataframe(g.head(300), width="stretch", hide_index=True, height=520, column_config={
        "Zaman": st.column_config.DatetimeColumn(format="DD.MM.YYYY HH:mm"),
        "Özet": st.column_config.TextColumn(width="large"), "KAP": st.column_config.LinkColumn(display_text="Aç ↗")})
    st.caption("Kaynak: KAP (kap.org.tr). Etiket; kâr payı, finansal rapor, ihale, sermaye artırımı ve kredi notu bildirimlerinde otomatik "
               "kurallarla verilir, hatalı olabilir. Serbest metinli haberler etiketsizdir. Etiketleri yalnız deneme aşamasındaki v3 modeli kullanır. "
               "Yatırım tavsiyesi değildir.")
    ortak.geri_bildirim("KAP Haberleri")
