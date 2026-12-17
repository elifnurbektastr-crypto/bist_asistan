"""Sekmelerin ortak kullandığı parçalar: veri yükleme (önbellekli), grafik teması, duyuru, geri bildirim."""

import math
import os
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
if str(KOK) not in sys.path:
    sys.path.insert(0, str(KOK))

import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from src import bulut, config  # noqa: E402
from src.data import anlik, cache, dividends  # noqa: E402
from src.depo import NOT_SINIRI, depo_al  # noqa: E402
from src.models import deney  # noqa: E402

# Grafik renkleri: sabit sıra (bir seri her grafikte aynı rengi alır). Karanlık temada aynı tonların
# koyu zemine göre ayarlanmış adımları kullanılır.
RENKLER = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
RENKLER_KOYU = ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#0ca30c", "#9085e9", "#e66767"]
METIN, IKINCIL, IZGARA, ZEMIN = "#14181f", "#5a6270", "#e3e6eb", "#f6f7f9"
TEMALAR = {
    "acik": {"zemin": ZEMIN, "metin": METIN, "ikincil": IKINCIL, "izgara": IZGARA, "eksen": "#c3c8d0"},
    "koyu": {"zemin": "#12161c", "metin": "#e8ebef", "ikincil": "#a9b1bd", "izgara": "#252b34", "eksen": "#3a424d"},
}


def koyu_mu() -> bool:
    """Kullanıcının tarayıcısı/telefonu karanlık temada mı? (Streamlit cihaz temasını bildirir.)"""
    try:
        return st.context.theme.type == "dark"
    except Exception:
        return False

YASAL_UYARI = ("Bu uygulama eğitim ve portföy amaçlıdır; **yatırım tavsiyesi değildir**. "
               "Veriler gecikmelidir ve hata içerebilir. Geçmiş performans gelecek sonuçların garantisi değildir.")


# ---------------------------------------------------------------------------
# Veri (internete gitmez; veriyi admin tarafı günceller)
# ---------------------------------------------------------------------------

GIZLI_AYARLAR = ("SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY", "BIST_BULUT", "SINYALLER_ACIK")


def _secrets_ortama_aktar() -> None:
    """Streamlit Cloud 'Secrets' değerlerini ortam değişkenlerine aktarır (src/ modülleri os.getenv okur)."""
    try:
        for ad in GIZLI_AYARLAR:
            if ad in st.secrets and not os.getenv(ad):
                os.environ[ad] = str(st.secrets[ad])
    except Exception:   # yerelde secrets.toml yoksa st.secrets hata verir; .env kullanılır
        pass


def _bulut_ayarli() -> bool:
    _secrets_ortama_aktar()
    a = bulut.ayarlar()
    return bool(a["url"] and (a["publishable"] or a["secret"]))


@st.cache_resource(ttl=900, show_spinner="Veri buluttan alınıyor…")
def bulut_verisi() -> str | None:
    """Supabase ayarlıysa (yerelde de, bulutta da) GitHub'daki günlük görevin topladığı veriyi indirir.

    Sadece değişen dosyalar iner; 15 dakikada en fazla bir kez kontrol edilir. Bilgisayarda zamanlanmış
    görev olmadığı için yerel önbellek ancak bu yolla güncel kalır.
    """
    if not _bulut_ayarli():
        return None
    try:
        return bulut.indir()
    except Exception:   # internet yoksa eldeki önbellekle devam et
        return None


@st.cache_data(ttl=900, show_spinner="Veri yükleniyor…")
def piyasa_verisi() -> dict:
    """Hisseler, endeks, kur ve makro veri (sadece önbellekten; bulutta önce Supabase'den indirilir)."""
    bulut_verisi()
    veri, endeks, kur, makro = deney.onbellekten_veri()
    return {"veri": veri, "endeks": endeks, "kur": kur, "makro": makro,
            "son_tarih": max(df.index[-1] for df in veri.values())}


@st.cache_data(ttl=3600)
def temettu_tablosu() -> pd.DataFrame:
    """Temettü özeti + (varsa) yaklaşan hak kullanım tarihleri."""
    p = piyasa_verisi()
    ozet = dividends.temettu_ozeti(p["veri"], p["son_tarih"])
    yaklasan = cache.oku("yaklasan", "temettu")
    if yaklasan is not None:
        ozet = ozet.join(yaklasan[["hak_kullanim_tarihi", "kalan_gun", "durum"]])
    return ozet


@st.cache_data(ttl=3600)
def onbellek_tablosu(ad: str, klasor: str) -> pd.DataFrame | None:
    bulut_verisi()
    return cache.oku(ad, klasor)


def kodlar() -> list[str]:
    return sorted(s.replace(".IS", "") for s in piyasa_verisi()["veri"])


MOBIL_STIL = """
<style>
/* Rakamlar sabit genişlikte: fiyat ve yüzde sütunları alt alta hizalı durur */
[data-testid="stMetricValue"], [data-testid="stMetricDelta"], [data-testid="stDataFrame"], .ust-fiyat { font-variant-numeric: tabular-nums; }
[data-testid="stMainBlockContainer"] { padding-top: 2.2rem; }
[data-testid="stMetricValue"] { font-weight: 500; letter-spacing: -0.01em; }
/* Sekmeler: seçili sekme hafif zeminli bir hap */
[data-testid="stTabs"] [role="tablist"] { gap: 0.25rem; padding: 0.25rem; border-radius: 0.7rem; width: fit-content;
    max-width: 100%; overflow-x: auto; background: var(--yuzey); border: 1px solid var(--kenar); box-shadow: none; }
[data-testid="stTab"] { padding: 0.4rem 0.95rem !important; border-radius: 0.5rem; margin: 0 !important; }
[data-testid="stTab"] p { font-size: 0.92rem; font-weight: 500; }
[data-testid="stTab"] { border-bottom: none !important; box-shadow: none !important; }
[data-testid="stTab"]::after, [data-testid="stTab"]::before { display: none !important; }
[data-testid="stTab"][aria-selected="true"] { background: var(--zemin) !important;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.18) !important; }

/* Göstergeler: başlık küçük ve sakin, değer büyük; her biri hafif zeminli bir kutuda */
[data-testid="stMetric"] { background: var(--yuzey); border: 1px solid var(--kenar); border-radius: 0.7rem;
                           padding: 0.8rem 1rem 0.7rem; height: 100%; }
[data-testid="stMetricLabel"] p { font-size: 0.8rem; opacity: 0.75; }
[data-testid="stMetricValue"] { font-size: 1.6rem; }
[data-testid="stExpander"] details { border-radius: 0.7rem; border-color: var(--kenar); }

/* Üst satır: uygulama adı solda, verinin tarihi sağda */
.ust { display: flex; justify-content: space-between; align-items: baseline; gap: 1rem; flex-wrap: wrap;
       padding-bottom: 0.9rem; margin-bottom: 0.4rem; border-bottom: 1px solid rgba(128, 138, 152, 0.28); }
.ust-ad { font-size: 1.35rem; font-weight: 600; letter-spacing: -0.015em; margin: 0; }
.ust-ad span { font-weight: 400; opacity: 0.62; }
.ust-tarih { font-size: 0.85rem; opacity: 0.72; }

/* Fiyat satırı: kod, fiyat, değişim ve seans durumu tek satırda */
.ust-fiyat { display: flex; align-items: baseline; gap: 0.9rem; flex-wrap: wrap; margin: 0.2rem 0 0.6rem; }
.ust-fiyat .kod { font-size: 1rem; font-weight: 600; }
.ust-fiyat .fiyat { font-size: 2rem; font-weight: 500; letter-spacing: -0.02em; }
.ust-fiyat .artis { color: #1e8e5a; font-weight: 500; }
.ust-fiyat .azalis { color: #d2423b; font-weight: 500; }
.ust-fiyat .durum { font-size: 0.85rem; opacity: 0.72; }
.ust-fiyat .nokta { display: inline-block; width: 0.5rem; height: 0.5rem; border-radius: 50%;
                    margin-right: 0.35rem; vertical-align: 0.08rem; background: #8a929e; }
.ust-fiyat .nokta.acik { background: #1e8e5a; }

/* Kenar çubuğundaki yasal uyarı: sarı kutu yerine sakin bir not */
.yasal { font-size: 0.82rem; line-height: 1.45; opacity: 0.8; border-left: 2px solid #c98a12; padding-left: 0.7rem; }

@media (max-width: 640px) {
  .ust-ad { font-size: 1.15rem; } .ust-fiyat .fiyat { font-size: 1.6rem; }
  [data-testid="stMainBlockContainer"] { padding: 1.2rem 0.8rem 3rem; }
  h1 { font-size: 1.45rem !important; line-height: 1.25 !important; padding-top: 0.2rem !important; }
  [data-baseweb="tab"] { font-size: 0.85rem; padding: 0.4rem 0.5rem; }
  /* Metrik satırları: telefonda ikişer ikişer yan yana (Streamlit normalde hepsini alt alta dizer) */
  [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [data-testid="stMetric"]) {
    flex-wrap: wrap !important; gap: 0.6rem 0.8rem !important; }
  [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [data-testid="stMetric"]) > [data-testid="stColumn"] {
    flex: 1 1 calc(50% - 0.8rem) !important; width: calc(50% - 0.8rem) !important; min-width: calc(50% - 0.8rem) !important; }
  [data-testid="stMetricValue"] { font-size: 1.35rem !important; }
  h2 { font-size: 1.2rem !important; } h3 { font-size: 1.05rem !important; }
  [data-testid="stMetricLabel"] p { font-size: 0.8rem !important; }
}
</style>
"""


def mobil_stil() -> None:
    """Sayfanın stil kuralları; renk değişkenleri seçili temaya (açık/koyu) göre verilir."""
    r = ("--yuzey: #1b2027; --kenar: #2c333d; --zemin: #252b34;" if koyu_mu()
         else "--yuzey: #eceef2; --kenar: #d9dde3; --zemin: #ffffff;")
    st.markdown(MOBIL_STIL.replace("<style>", "<style>\n:root { " + r + " }", 1), unsafe_allow_html=True)


def temaya_uyarla(fig: go.Figure) -> go.Figure:
    """Grafiği kullanıcının temasına (açık/karanlık) göre boyar: zemin, yazı, ızgara ve seri renkleri."""
    koyu = koyu_mu()
    r = TEMALAR["koyu" if koyu else "acik"]
    fig.update_layout(paper_bgcolor=r["zemin"], plot_bgcolor=r["zemin"], font_color=r["ikincil"],
                      title_font_color=r["metin"], legend_font_color=r["ikincil"],
                      hoverlabel=dict(bgcolor=r["zemin"], font_color=r["metin"], bordercolor=r["eksen"]))
    fig.update_xaxes(linecolor=r["eksen"], gridcolor=r["izgara"])
    fig.update_yaxes(linecolor=r["eksen"], gridcolor=r["izgara"])
    for a in fig.layout.annotations:
        a.font.color = r["metin"]
    if koyu:   # açık temaya göre seçilmiş seri renklerini karanlık temadaki karşılıklarıyla değiştir
        eslesme = dict(zip(RENKLER, RENKLER_KOYU))
        for iz in fig.data:
            for alan in ("line", "marker"):
                nesne = getattr(iz, alan, None)
                renk = getattr(nesne, "color", None) if nesne is not None else None
                if isinstance(renk, str) and renk in eslesme:
                    nesne.color = eslesme[renk]
    return fig


def ciz(fig: go.Figure, **_) -> None:
    """Bütün Plotly grafikleri buradan çizilir. Telefonda: başlık grafiğin üstüne metin olarak alınır
    (Plotly başlığı kaydırmaz, kesilir), açıklama alta iner, yükseklik azalır, araç simgeleri gizlenir."""
    # Tarih eksenleri Türkçe sayısal biçimde (Streamlit'in Plotly'sinde Türkçe ay adları yok: "Jan 2026" yerine)
    x = getattr(fig.data[0], "x", None) if fig.data else None
    if x is not None and len(x) and pd.api.types.is_datetime64_any_dtype(pd.Series(x[:1])):
        fig.update_xaxes(tickformat="%m.%Y", hoverformat="%d.%m.%Y")
    temaya_uyarla(fig)
    if mobil_mi():
        baslik = fig.layout.title.text
        if baslik:
            st.markdown(f"**{baslik}**")
        fig.layout.annotations = ()   # çizgi sonu değer etiketleri dar ekranda üst üste biner
        fig.update_layout(title=None, height=min(fig.layout.height or 380, 320),
                          margin=dict(l=4, r=8, t=10, b=10), font=dict(size=11),
                          legend=dict(orientation="h", yanchor="top", y=-0.18, x=0))
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    else:
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": "hover", "displaylogo": False})


def alt_bilgi() -> None:
    """Sayfanın en altı: yasal uyarı (telefonda yan menü kapalı geldiği için burada da gösterilir)."""
    st.divider()
    st.caption(YASAL_UYARI.replace("**", ""))


def mobil_mi() -> bool:
    """Tarayıcı telefon/tablet mi? (User-Agent başlığına göre; test ortamında başlık yoksa False)."""
    try:
        ua = (st.context.headers.get("User-Agent") or "").lower()
    except Exception:
        return False
    return any(k in ua for k in ("mobi", "android", "iphone", "ipad"))


# ---------------------------------------------------------------------------
# Canlı (gün içi, 15 dk gecikmeli) veri
# ---------------------------------------------------------------------------

@st.cache_resource
def _yahoo_durumu() -> dict:
    """Yahoo isteği başarısız olursa kısa bir süre tekrar denenmez (her dakika boşuna beklenmesin)."""
    return {"engel_bitis": pd.Timestamp(0, tz="UTC")}


def _yahoodan(semboller: list[str], aralik: str, zaman_asimi: float) -> pd.DataFrame:
    """Yahoo'dan doğrudan gün içi mum (15 dk gecikmeli); hata olursa 2 dakika denenmez."""
    durum = _yahoo_durumu()
    simdi = pd.Timestamp.now(tz="UTC")
    if simdi < durum["engel_bitis"]:
        return pd.DataFrame()
    t = anlik.yahoodan_cek(semboller, zaman_asimi, aralik, "5d")
    if t.empty:
        durum["engel_bitis"] = simdi + pd.Timedelta(minutes=2)
    return t


@st.cache_data(ttl=120, show_spinner="Canlı fiyatlar alınıyor…")
def toplu_canli() -> pd.DataFrame | None:
    """Bütün hisselerin 5 dakikalık mumları: Yahoo'dan doğrudan (~5 sn); olmazsa Supabase'deki son kopya."""
    t = _yahoodan([config.yf_sembol(k) for k in kodlar()], "5m", 6)
    if len(t) and t["kod"].nunique() >= len(kodlar()) // 2:
        return t
    if _bulut_ayarli():
        try:
            bulut.indir(klasorler=[anlik.KLASOR])
        except Exception:
            pass
    return anlik.oku()


@st.cache_data(ttl=55, show_spinner=False)
def canli_mumlar(kod: str) -> pd.DataFrame | None:
    """Seçili hissenin 1 dakikalık mumları (Yahoo, 15 dk gecikmeli); olmazsa toplu kopyadan 5 dakikalık."""
    t = _yahoodan([config.yf_sembol(kod)], "1m", 4)
    if len(t):
        return t
    toplu = toplu_canli()
    if toplu is None or toplu.empty:
        return None
    t = toplu[toplu["kod"] == kod]
    return t if len(t) else None


def canli_ozet(kod: str) -> pd.Series | None:
    """Seçili hissenin son fiyatı, değişimi ve saati (anlik.anlik_tablo satırı)."""
    m = canli_mumlar(kod)
    if m is None or m.empty:
        return None
    t = anlik.anlik_tablo(m)
    return t.loc[kod] if kod in t.index else None


def seans_acik_mi(simdi: pd.Timestamp | None = None) -> bool:
    """BIST pay piyasası seansı (hafta içi 10:00-18:10) şu an açık mı? (Resmi tatiller hariç tutulmaz.)"""
    simdi = simdi or pd.Timestamp.now(tz=config.SAAT_DILIMI).tz_localize(None)
    dakika = simdi.hour * 60 + simdi.minute
    return simdi.dayofweek < 5 and 10 * 60 <= dakika <= 18 * 60 + 10


@st.fragment(run_every=60)
def canli_fiyat_karti(kod: str) -> None:
    """Seçili hissenin canlı fiyatı; her dakika kendiliğinden yenilenir ve verinin yaşını gösterir."""
    ozet = canli_ozet(kod)
    if ozet is None:
        st.caption("Canlı fiyat şu an alınamadı; son kesinleşmiş kapanış gösteriliyor.")
        return
    simdi = pd.Timestamp.now(tz=config.SAAT_DILIMI).tz_localize(None)
    yas = max(0, int((simdi - ozet["zaman"]).total_seconds() // 60))
    acik = seans_acik_mi(simdi)
    if acik:
        durum = f'<span class="nokta acik"></span>Seans açık, fiyat {yas} dk önceki (15 dk gecikmeli, her dakika yenilenir)'
    else:
        durum = f'<span class="nokta"></span>Seans kapalı, son işlem {ozet["zaman"]:%d.%m %H:%M}'
    yon = "artis" if ozet["degisim"] >= 0 else "azalis"
    fiyat = f"{ozet['son_fiyat']:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    degisim = f"{ozet['degisim']:+.2%}".replace(".", ",")
    st.markdown(f'<div class="ust-fiyat"><span class="kod">{kod}</span><span class="fiyat">{fiyat} ₺</span>'
                f'<span class="{yon}">{degisim}</span><span class="durum">{durum}</span></div>',
                unsafe_allow_html=True)
    if acik and yas > 20:
        st.warning(f"Fiyat {yas} dakika eski: kaynak şu an gecikiyor ya da erişimi engelliyor.")


def canli_durum_metni() -> str:
    """Kenar çubuğu için: canlı verinin saati ya da neden olmadığı."""
    toplu = toplu_canli()
    if toplu is None or toplu.empty:
        return "Gün içi fiyat şu an alınamıyor."
    son = toplu["zaman"].max()
    simdi = pd.Timestamp.now(tz=config.SAAT_DILIMI).tz_localize(None)
    seans_acik = simdi.dayofweek < 5 and 10 <= simdi.hour < 18
    if seans_acik and simdi - son > pd.Timedelta(minutes=45):
        return f"Gün içi fiyat {son:%d.%m %H:%M} itibarıyla; kaynak gecikiyor."
    return f"Gün içi fiyat {son:%H:%M} itibarıyla (15 dk gecikmeli)." if seans_acik else \
        f"Seans kapalı. Son işlem {son:%d.%m %H:%M}."


def gunluk_canli(df: pd.DataFrame, kod: str) -> pd.DataFrame:
    """Günlük tabloya, henüz kesinleşmemiş bugünkü (ya da en son) mumu gün içi veriden ekler.

    Sadece görüntüleme içindir; model ve backtest bu satırı görmez.
    """
    m = canli_mumlar(kod)
    if m is None:
        return df
    mum = anlik.bugunku_mum(m, kod)
    if mum is None or mum.name <= df.index[-1]:
        return df
    yeni = pd.DataFrame([mum.to_dict()], index=[mum.name])
    for s in ["acilis", "yuksek", "dusuk", "kapanis"]:
        yeni[f"duz_{s}"] = yeni[s]
    yeni["bolunme"] = 0.0
    yeni["temettu"] = yeni["temettu_duz"] = 0.0
    return pd.concat([df, yeni[df.columns.intersection(yeni.columns)]])


# ---------------------------------------------------------------------------
# Grafik
# ---------------------------------------------------------------------------

def tema(fig: go.Figure, baslik: str = "", y_baslik: str = "", yukseklik: int = 380,
         y_yuzde: bool = False) -> go.Figure:
    """Ortak sade görünüm: açık zemin, ince ızgara, üstte yatay açıklama, tek eksen."""
    fig.update_layout(
        title=dict(text=baslik, font=dict(size=16, color=METIN, weight=500), x=0, xanchor="left"),
        height=yukseklik, margin=dict(l=10, r=60, t=50 if baslik else 20, b=10),
        paper_bgcolor=ZEMIN, plot_bgcolor=ZEMIN, font=dict(color=IKINCIL, size=12),
        hovermode="x unified", legend=dict(orientation="h", yanchor="bottom", y=1.0, x=0, title=None),
        hoverlabel=dict(bgcolor="white", font_color=METIN),
    )
    fig.update_xaxes(showgrid=False, linecolor="#c3c8d0", ticks="", showspikes=True, spikemode="across",
                     spikethickness=1, spikedash="dot", spikecolor="#8a929e")
    fig.update_yaxes(gridcolor=IZGARA, griddash="dot", zeroline=False, title=y_baslik,
                     tickformat=".0%" if y_yuzde else None)
    return fig


def cizgiler(seriler: dict[str, pd.Series], baslik: str, y_baslik: str = "", log: bool = False,
             yuzde: bool = False, etiket: bool = True) -> go.Figure:
    """Birden çok çizgi; her serinin sonuna değer etiketi (en fazla 4 seride)."""
    fig = go.Figure()
    for i, (ad, s) in enumerate(seriler.items()):
        s = s.dropna()
        fig.add_trace(go.Scatter(x=s.index, y=s.values, name=ad, mode="lines",
                                 line=dict(color=RENKLER[i % len(RENKLER)], width=2),
                                 hovertemplate="%{y:.1%}" if yuzde else "%{y:,.2f}"))
        if etiket and len(seriler) <= 4 and len(s):
            # Log eksende plotly açıklama konumunu log10 cinsinden ister
            y = math.log10(max(s.iloc[-1], 1e-9)) if log else s.iloc[-1]
            fig.add_annotation(x=s.index[-1], y=y, text=f"{s.iloc[-1]:.0%}" if yuzde else f"{s.iloc[-1]:,.0f}",
                               showarrow=False, xanchor="left", xshift=6, font=dict(color=METIN, size=11))
    tema(fig, baslik, y_baslik, y_yuzde=yuzde)
    if log:
        fig.update_yaxes(type="log")
    return fig


# ---------------------------------------------------------------------------
# Duyuru, geri bildirim, uyarı
# ---------------------------------------------------------------------------

def duyurular() -> None:
    """Admin'in yayınladığı aktif duyuruları sayfanın üstünde gösterir."""
    try:
        tablo = depo_al().aktif_duyurular()
    except Exception:   # depo erişilemezse uygulama çalışmaya devam etsin
        return
    for _, d in tablo.iterrows():
        metin = f"**{d['baslik']}** — {d['metin']}"
        {"onemli": st.error, "uyari": st.warning}.get(d["tur"], st.info)(metin)


def geri_bildirim(sekme: str) -> None:
    """Sekme altında kısa geri bildirim: 👍/👎 ve en fazla 200 karakter not (oturum başına bir kez)."""
    anahtar = f"gb_gonderildi_{sekme}"
    st.divider()
    if st.session_state.get(anahtar):
        st.caption("Geri bildiriminiz kaydedildi. Teşekkürler.")
        return
    sol, sag = st.columns([1, 4])
    with sol:
        st.caption("Bu sekme işinize yaradı mı?")
        puan = st.feedback("thumbs", key=f"gb_puan_{sekme}")
    with sag:
        notu = st.text_input("Kısa not (isteğe bağlı)", max_chars=NOT_SINIRI, key=f"gb_not_{sekme}",
                             placeholder="Ör. şu filtre de olsa iyi olurdu")
    if puan is not None and st.button("Gönder", key=f"gb_gonder_{sekme}"):
        try:
            depo_al().geri_bildirim_ekle(sekme, 1 if puan == 1 else -1, notu)
            st.session_state[anahtar] = True
            st.rerun()
        except Exception:
            st.warning("Geri bildirim şu an kaydedilemedi.")


def kenar_cubugu() -> None:
    """Proje bilgisi, veri tarihi ve yasal uyarı."""
    p = piyasa_verisi()
    with st.sidebar:
        st.markdown("**Veri**")
        st.markdown(f"Son kesinleşmiş kapanış {p['son_tarih']:%d.%m.%Y}, BIST 100'den {len(p['veri'])} hisse.  \n"
                    + canli_durum_metni())
        st.caption("Kaynaklar: Yahoo Finance (15 dk gecikmeli) ve TCMB EVDS. Gerçek zamanlı BIST verisi lisanslıdır.")
        st.markdown(f'<p class="yasal">{YASAL_UYARI.replace("**", "")}</p>', unsafe_allow_html=True)


def ust_satir() -> None:
    """Sayfanın üstü: uygulama adı ve verinin tarihi (büyük başlık yerine tek sakin satır)."""
    p = piyasa_verisi()
    st.markdown(f'<div class="ust"><div class="ust-ad" role="heading" aria-level="1">BIST <span>Araştırma Asistanı</span></div>'
                f'<span class="ust-tarih">Kapanış verisi {p["son_tarih"]:%d.%m.%Y}</span></div>',
                unsafe_allow_html=True)
