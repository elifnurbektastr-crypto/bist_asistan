"""Model Performansı sekmesi: walk-forward ve ileri test sonuçları.

Güncel sinyaller burada GÖSTERİLMEZ (yatırım tavsiyesi algısı ve SPK düzenlemesi nedeniyle);
sadece modelin geçmişte ne kadar başarılı/başarısız olduğu gösterilir.
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from sklearn.metrics import roc_auc_score

from app import ortak
from src import config
from src.ileri_test import karsilastirma, kayit
from src.ileri_test import v2 as it_v2
from src.ileri_test import v3 as it_v3
from src.ileri_test import v4 as it_v4
from src.ileri_test import sonuc as it_sonuc

MODEL_ADLARI = {"lightgbm_ince_ayar": "LightGBM + hisseye ince ayar", "lightgbm_grup": "LightGBM grup",
                "lightgbm": "LightGBM", "lojistik": "Lojistik regresyon", "rastgele_orman": "Random forest",
                "hep_yukselir": "Hep yükselir (çıta)", "rastgele": "Rastgele (çıta)"}


@st.cache_data(ttl=3600)
def _walk_forward_ozeti() -> tuple[pd.DataFrame, pd.DataFrame] | None:
    t = ortak.onbellek_tablosu("tahminler", "model")
    if t is None:
        return None
    t = t.assign(dogru=((t["olasilik"] > 0.5) == (t["gercek"] == 1)).astype(float))
    yillik = t.groupby(["model", "yil"])["dogru"].mean().unstack("model")
    ozet = pd.DataFrame({
        "Doğruluk": t.groupby("model")["dogru"].mean(),
        "AUC": t.groupby("model").apply(lambda g: roc_auc_score(g["gercek"], g["olasilik"])
                                        if g["olasilik"].nunique() > 1 else float("nan")),
    }).rename(index=MODEL_ADLARI).sort_values("Doğruluk", ascending=False)
    return ozet, yillik


MODEL_TABLOSU = pd.DataFrame([
    ("v1", "25.11.2026", "Canlı ileri testte (ilk tahmin 27.11)",
     "Günlük fiyat ve hacim (Yahoo Finance): son 1/5/20/60 günlük getiri, oynaklık, 20 ve 50 günlük ortalamaya uzaklık, "
     "RSI, hacim oranı, gün içi aralık, endekse göre getiri. Toplam 14 özellik.", "52,03", "2021–2026"),
    ("v2", "14.12.2026", "Canlı ileri testte (ilk tahmin 14.12)",
     "v1'in verileri ve mum formasyonları: gövde, gölgeler, boşluklar, doji, yutan ve çekiç gibi kalıplar.", "52,31", "2021–2026"),
    ("v3", "14.12.2026", "Canlı ileri testte (ilk tahmin 14.12)",
     "v2'nin verileri, grafik formasyonları (destek, direnç, tepe ve dip eğimi) ve KAP haber etiketleri "
     "(son 5 ve 20 günde olumlu/olumsuz bildirim sayısı).", "52,12", "2021–2026"),
    ("v4", "15.12.2026", "Canlı ileri testte (ilk tahmin 21.12)",
     "v3'ün verileri ve çeyreklik bilançolar (İş Yatırım): F/K, PD/DD, satış/piyasa değeri, özkaynak kârlılığı, net marj, "
     "borç/özkaynak, reel kâr ve satış büyümesi. Rakamlar raporun KAP'ta yayınlandığı günden itibaren kullanılır.",
     "52,04", "2021–2026"),
], columns=["Model", "Oluşturulma", "Durum", "Dayandığı veriler", "Geçmiş test AUC ×100", "Test dönemi"])

OLCU_ADLARI = {"isabet": "İsabet", "siralama_gucu": "Sıralama gücü (AUC)", "guclu_al_sayisi": "Güçlü al sayısı",
               "guclu_al_getiri": "Güçlü al ort. 5 günlük getiri"}


@st.cache_data(ttl=900)
def _canli_karsilastirma() -> tuple:
    """Canlı ileri testteki dört modelin yan yana sonuçları, tahmin günü sayıları ve kayıt bütünlüğü."""
    modeller = {"v1": kayit.tum_tahminler(), "v2": it_v2.tahminler(), "v3": it_v3.tahminler(), "v4": it_v4.tahminler()}
    gunler = {ad: (t["tahmin_tarihi"].nunique() if t is not None and len(t) else 0) for ad, t in modeller.items()}
    saglam = {"v1": not kayit.dogrula(), "v2": not it_v2.dogrula(), "v3": not it_v3.dogrula(), "v4": not it_v4.dogrula()}
    veri = ortak.piyasa_verisi()["veri"]
    s1 = it_sonuc.sonuclari_hesapla(modeller["v1"], veri) if gunler["v1"] else pd.DataFrame()
    tamam = s1[s1["durum"] == "tamamlandı"] if len(s1) else s1
    v1_oz = it_sonuc.ozet(tamam) if len(tamam) else None
    ilk = {ad: (t["tahmin_tarihi"].min() if gunler[ad] else None) for ad, t in modeller.items()}
    gunluk = {}
    for ad, t in modeller.items():
        if not gunler[ad]:
            continue
        r = s1 if ad == "v1" else it_sonuc.sonuclari_hesapla(t, veri)
        r = r[r["durum"] == "tamamlandı"]
        if len(r):
            gunluk[ad] = r.groupby("tahmin_tarihi").agg(isabet=("model_dogru", "mean"), hep=("gercek_yon", "mean"))
    uc = {ad: t for ad, t in modeller.items() if ad != "v4"}   # v4 21.12'de başladı; v1-v3 karşılaştırması onu beklemesin
    return karsilastirma.tablo(uc, veri), karsilastirma.tablo(modeller, veri), gunler, saglam, v1_oz, ilk, gunluk


GECMIS_ISABET = {"v1": 0.5265, "v2": 0.5282, "v3": 0.5175, "v4": 0.5170}   # makale Tablo 3 (düzeltilmiş veri)
HEP_YUKSELIR_2021 = 0.530


def _gecmis_test_grafigi() -> None:
    """Dört modelin geçmiş testteki isabeti (yüzde), 'hep yükselir' çıtasıyla. Çubuklar sıfırdan başlar."""
    adlar = list(GECMIS_ISABET)
    canli = [d.startswith("Canlı ileri") for d in MODEL_TABLOSU.set_index("Model").loc[adlar, "Durum"]]
    fig = go.Figure(go.Bar(
        x=[GECMIS_ISABET[a] for a in adlar], y=adlar, orientation="h",
        marker_color=[ortak.RENKLER[0] if c else "#8a929e" for c in canli],
        text=[f"%{GECMIS_ISABET[a] * 100:.1f}".replace(".", ",") for a in adlar], textposition="inside", insidetextanchor="end",
        textfont=dict(color="white", size=13), hovertemplate="%{y}: %{x:.1%}<extra></extra>", showlegend=False))
    fig.add_vline(x=HEP_YUKSELIR_2021, line=dict(color="#d2423b", dash="dash", width=1.5))
    fig.add_annotation(x=HEP_YUKSELIR_2021, y=1.08, yref="paper", showarrow=False, xanchor="left", xshift=4,
                       text="'hep yükselir' %53,0", font=dict(size=11, color="#d2423b"))
    ortak.tema(fig, "Dört modelin geçmiş testteki isabeti: hiçbiri 'hep yükselir' çıtasını geçemiyor", "",
               yukseklik=280)
    fig.update_xaxes(range=[0, 0.62], tickformat=".0%", title="Doğru tahmin oranı, 2021–2026")
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_layout(hovermode="closest", bargap=0.35)
    ortak.ciz(fig)
    st.caption("Aynı 2021–2026 günleri ve hisseleri üzerinde, eğitimde görülmemiş yıllar. 'Hep yükselir' her hisse "
               "için yükselir demektir; bu dönemde hisselerin %53'ü 5 günde yükseldiği için yenmesi zor bir çıtadır.")


def _gunluk_isabet_grafigi(gunluk: dict) -> None:
    """Canlı ileri test: tahmin gününe göre isabet; kesik çizgi aynı günlerde 'hep yükselir' isabeti."""
    fig = go.Figure()
    for i, (ad, g) in enumerate(gunluk.items()):
        fig.add_trace(go.Scatter(x=[f"{d:%d.%m}" for d in g.index], y=g["isabet"], name=ad, mode="lines+markers",
                                 line=dict(color=ortak.RENKLER[i], width=2), marker=dict(size=8),
                                 hovertemplate=f"{ad}: " + "%{y:.0%}<extra></extra>"))
    hep = pd.concat([g["hep"] for g in gunluk.values()], axis=1).mean(axis=1)
    fig.add_trace(go.Scatter(x=[f"{d:%d.%m}" for d in hep.index], y=hep, name="hep yükselir (çıta)", mode="lines+markers",
                             line=dict(color="#8a929e", dash="dash", width=1.5), marker=dict(size=7, symbol="diamond"),
                             hovertemplate="çıta: %{y:.0%}<extra></extra>"))
    fig.add_hline(y=0.5, line=dict(color="#8a929e", dash="dot", width=1))
    ortak.tema(fig, "Canlı ileri test: tahmin gününe göre isabet", y_yuzde=True, yukseklik=320)
    fig.update_xaxes(type="category", title="Tahmin günü")
    fig.update_yaxes(range=[0, 1])
    ortak.ciz(fig)
    st.caption("Her nokta o gün yazılan 100 tahminin 5 iş günü sonra kaçının tuttuğu. Az gün varken dalgalanma çok "
               "büyüktür; piyasanın düştüğü haftalarda bütün modeller birlikte düşer.")


def _toplam_tablosu(r: pd.Series, adlar: list[str], kim: str) -> None:
    g = pd.DataFrame({ad: {OLCU_ADLARI[o]: r.get(f"{ad}_{o}") for o in OLCU_ADLARI} for ad in adlar}).T
    st.caption(f"{kim} tahmin ettiği ve sonucu kesinleşen {r['durum']}. "
               f"Aynı günlerde 'hep yükselir' tahmininin isabeti: %{r['hep_yukselir_isabet'] * 100:.1f}".replace(".", ","))
    st.dataframe(g.style.format({"İsabet": "{:.1%}", "Sıralama gücü (AUC)": "{:.3f}", "Güçlü al sayısı": "{:,.0f}",
                                 "Güçlü al ort. 5 günlük getiri": "{:+.2%}"}, na_rep="–"), width="stretch")


def _canli_bolum() -> None:
    st.subheader("Canlı ileri test")
    st.markdown("v1, v2, v3 ve v4 her iş günü 19:35'te aynı 100 hisse için tahmin yazar. Her tahmin 5 iş günü sonraki "
                "açılış fiyatıyla sonuçlanır. Kayıtlar SHA-256 zinciriyle kilitlidir; kaçan gün sonradan doldurulmaz.")
    tablo, tablo4, gunler, saglam, v1_oz, ilk, gunluk = _canli_karsilastirma()
    kutular = st.columns(4)
    for kutu, ad in zip(kutular, ["v1", "v2", "v3", "v4"]):
        bas = f"{ilk[ad]:%d.%m}'den beri" if ilk[ad] is not None else ("21.12'de başlıyor" if ad == "v4" else "henüz yok")
        kutu.metric(f"{ad}: tahmin yazılan gün ({bas})", gunler[ad], "kayıt sağlam" if saglam[ad] else "kayıtta sorun var",
                    delta_color="off" if saglam[ad] else "inverse")
    if v1_oz is not None:
        st.markdown(f"**v1'in kendi sonuçları** (27.11'den beri, kesinleşen {v1_oz['tamamlanan']:,} tahmin)")
        a, b, c = st.columns(3)
        a.metric("v1 isabeti", f"{v1_oz['model_isabeti']:.1%}")
        b.metric("Aynı tahminlerde 'hep yükselir'", f"{v1_oz['hep_yukselir_isabeti']:.1%}")
        c.metric("v1 güçlü al isabeti", "–" if pd.isna(v1_oz.get("guclu_al_isabeti")) else f"{v1_oz['guclu_al_isabeti']:.1%}")
    if gunluk:
        _gunluk_isabet_grafigi(gunluk)
    toplam = tablo[tablo["tahmin_gunu"] == "TOPLAM"] if len(tablo) else tablo
    if toplam.empty:
        st.info("Modellerin yan yana karşılaştırması için ortak bir günün sonuçlanması gerekiyor. v2 ve v3 14.12'de "
                "başladı; o günün tahminleri 22.12'de sonuçlanır ve karşılaştırma buradan dolmaya başlar. v4 21.12'de başlıyor.")
    else:
        _toplam_tablosu(toplam.iloc[0], ["v1", "v2", "v3"], "v1, v2 ve v3'ün")
    toplam4 = tablo4[tablo4["tahmin_gunu"] == "TOPLAM"] if len(tablo4) else tablo4
    if not toplam4.empty:
        _toplam_tablosu(toplam4.iloc[0], ["v1", "v2", "v3", "v4"], "v4 dahil dört modelin")
    if len(tablo4):
        with st.expander("Gün gün sonuçlar"):
            st.dataframe(tablo4, width="stretch", hide_index=True)


def _v1_gecmis_test() -> None:
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Model isabeti", "%52,3", "-2,1 puan (çıtaya göre)", delta_color="normal")
    k2.metric("'Hep yükselir' çıtası", "%54,4")
    k3.metric("AUC", "0,516", help="0,5 = yazı-tura; 1 = kusursuz sıralama")
    k4.metric("Volatilite tahmini hatası", "-%21", "basit yönteme göre", delta_color="off")
    st.warning("**Dürüst özet:** Yön tahmini modeli basit 'hep yükselir' tahminini geçemedi ve backtest'te "
               "maliyetler sonrası avantaj sağlamadı. Volatilite (risk) tahmini ise her yıl basit yöntemden iyiydi.")
    wf = _walk_forward_ozeti()
    if wf is None:
        return
    ozet, yillik = wf
    sol, sag = st.columns([3, 2])
    with sag:
        st.dataframe(ozet.style.format({"Doğruluk": "{:.1%}", "AUC": "{:.3f}"}, na_rep="–"), width="stretch")
    with sol:
        fig = go.Figure()
        for i, m in enumerate(["lightgbm_ince_ayar", "hep_yukselir"]):
            if m in yillik:
                fig.add_trace(go.Scatter(x=yillik.index, y=yillik[m], name=MODEL_ADLARI[m], mode="lines+markers",
                                         line=dict(color=ortak.RENKLER[i], width=2), marker=dict(size=8),
                                         hovertemplate="%{y:.1%}"))
        fig.add_hline(y=0.5, line=dict(color="#8a8984", dash="dot", width=1))
        ortak.ciz(ortak.tema(fig, "v1'in yıllara göre isabeti, 'hep yükselir' çıtasıyla", y_yuzde=True), width="stretch")


def goster(geri_bildirim: bool = True) -> None:
    st.markdown("Modeller, bir hissenin **ertesi gün açılışından 5 iş günü sonrasına** kadar yükselip yükselmeyeceğini "
                "tahmin etmeye çalışır. Geçmiş test sonuçları modellerin eğitimde **görmediği** yıllardandır (walk-forward).")
    st.subheader("Dört model ve dayandıkları veriler")
    _gecmis_test_grafigi()
    st.table(MODEL_TABLOSU.set_index("Model"))   # uzun metinler satıra sığsın diye tablo (kaydırmalı ızgara değil)
    st.caption("Geçmiş test AUC ×100: her gün hisseleri yükselecek ve düşecek diye doğru sıralama gücü; 50 yazı turadır.")
    st.caption("Her model bir öncekinin üstüne veri ekler. Ekler geçmiş testte anlamlı bir fark yaratmadı: v2 ile v3 "
               "arasındaki ve v4 ile v3 arasındaki farklar güven aralığının içinde. v4 15.12'deki denemede iyileşme göstermedi; yine de canlıda nasıl davrandığını görmek için 21.12'den beri diğerleriyle birlikte izleniyor.")
    _canli_bolum()
    with st.expander("v1 geçmiş test ayrıntısı"):
        _v1_gecmis_test()
    with st.expander("Deney günlüğü (tüm denemeler ve sonuçları)"):
        st.markdown((config.KOK_DIZIN / "docs" / "deney-gunlugu.md").read_text(encoding="utf-8"))
    if geri_bildirim:
        ortak.geri_bildirim("Model Performansı")
