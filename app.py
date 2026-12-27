import streamlit as st
import plotly.graph_objects as go
from art_engine import (
    HISTORICAL_PPP_TO_2026_USD,
    calculate_ppp_value,
    get_catalog_links,
    fetch_wikimedia_artworks,
    analyze_artist_with_gemini,
)

st.set_page_config(page_title="Art-Atlasz & PPP Katalógus", page_icon="🎨", layout="wide")

with st.sidebar:
    st.header("🎨 Art-Atlasz Beállítások")
    raw_secret = st.secrets.get("GEMINI_API_KEY", "") if "GEMINI_API_KEY" in st.secrets else ""
    default_key = str(raw_secret).strip().strip('"').strip("'")
    
    api_key = st.text_input("Google Gemini API Kulcs", value=default_key, type="password")

    selected_model = st.selectbox(
        "AI Modell:",
        ["gemini-3.8-flash", "gemini-3.5-flash-lite"]
    )

st.title("🏛️ Magyar & Nemzetközi Művészeti Katalógus (PPP & Sztárság Motor)")
st.caption("Élő múzeumi adatbázis-lekérdezés + Gemini AI műkereskedelmi elemzés + Vásárlóerő-paritás (PPP) kalkulátor")

col_search, col_btn = st.columns([4, 1])
with col_search:
    artist_query = st.text_input(
        "Művész neve (magyar vagy nemzetközi):",
        placeholder="Pl.: Szinyei Merse Pál, Csontváry Kosztka Tivadar, Egon Schiele, Frida Kahlo..."
    )
with col_btn:
    st.write("")
    st.write("")
    search_clicked = st.button("🔍 Elemzés indítása", type="primary", use_container_width=True)

tab1, tab2 = st.tabs(["🖼️ Művészprofil, Sztárság & Élő Galéria", "💱 Korabeli Ár ➔ Mai PPP Kalkulátor"])

# --- 1. FÜL: MŰVÉSZPROFIL ÉS ÉLŐ GALÉRIA ---
with tab1:
    if search_clicked and artist_query.strip():
        artist_clean = artist_query.strip()
        links = get_catalog_links(artist_clean)

        st.subheader(f"🔎 {artist_clean} – Összes mű megtekintése a katalógusokban:")
        
        btn_style = """
            display: inline-block; width: 100%; padding: 0.5rem; text-align: center;
            background-color: #f0f2f6; color: #31333F; border: 1px solid #d0d3d9;
            border-radius: 0.5rem; text-decoration: none; font-weight: 500;
        """
        
        b1, b2, b3, b4, b5 = st.columns(5)
        with b1:
            st.markdown(f'<a href="{links["mng"]}" target="_blank" rel="noopener noreferrer" style="{btn_style}">🇭🇺 Magyar Nemzeti Galéria ↗</a>', unsafe_allow_html=True)
        with b2:
            st.markdown(f'<a href="{links["virag_judit"]}" target="_blank" rel="noopener noreferrer" style="{btn_style}">🔨 Virág Judit Galéria ↗</a>', unsafe_allow_html=True)
        with b3:
            st.markdown(f'<a href="{links["louvre"]}" target="_blank" rel="noopener noreferrer" style="{btn_style}">🇫🇷 Louvre Gyűjtemény ↗</a>', unsafe_allow_html=True)
        with b4:
            st.markdown(f'<a href="{links["sothebys"]}" target="_blank" rel="noopener noreferrer" style="{btn_style}">🏛️ Sotheby\'s ↗</a>', unsafe_allow_html=True)
        with b5:
            st.markdown(f'<a href="{links["christies"]}" target="_blank" rel="noopener noreferrer" style="{btn_style}">🏛️ Christie\'s ↗</a>', unsafe_allow_html=True)

        st.divider()

        col_left, col_right = st.columns([3, 2])

        with col_left:
            st.subheader(f"📖 Műkereskedelmi & Történeti Dosszié: {artist_clean}")
            if not api_key or not api_key.strip():
                st.error("Add meg a Gemini API kulcsodat a bal oldali sávban!")
            else:
                with st.spinner("Életmű, korabeli sztárság és PPP-értékek elemzése..."):
                    try:
                        report = analyze_artist_with_gemini(api_key, artist_clean, selected_model)
                        st.markdown(report)
                    except Exception as e:
                        st.error(f"Hiba az AI elemzés közben: {e}")

        with col_right:
            st.subheader("🖼️ Élő Közgyűjteményi Képek (Wikimedia)")
            with st.spinner("Festmények betöltése..."):
                wiki_arts = fetch_wikimedia_artworks(artist_clean, limit=8)
                st.metric("Betöltött reprodukciók", f"{len(wiki_arts)} db")

                if wiki_arts:
                    for art in wiki_arts:
                        with st.container(border=True):
                            st.image(art["image_url"], use_container_width=True)
                            st.markdown(f"**{art['title']}**")
                            st.caption(f"Év: {art['date']} | [Eredeti fájl ↗]({art['page_url']})")
                else:
                    st.info("Ehhez a kereséshez nincs nyílt kép a Wikimedia adatbázisában – használd a fenti MNG és Virág Judit Galéria gombokat az összes mű megtekintéséhez!")

# --- 2. FÜL: INTERAKTÍV PPP KALKULÁTOR ---
with tab2:
    st.subheader("💱 Korabeli Műtermi Ár vs. Mai Vásárlóerő (PPP) & Aukciós Érték")
    st.markdown("Számold ki, mennyit ért volna ma egy korabeli eladási ár, és hasonlítsd össze egy mai aukciós leütéssel!")

    c1, c2, c3 = st.columns(3)
    with c1:
        era = st.selectbox("Korabeli pénznem és korszak:", list(HISTORICAL_PPP_TO_2026_USD.keys()))
    with c2:
        orig_price = st.number_input("Korabeli eladási ár (eredeti pénznemben):", min_value=1.0, value=1500.0, step=100.0)
    with c3:
        modern_auction_usd = st.number_input("Mai becsült aukciós ár (USD):", min_value=100.0, value=250000.0, step=5000.0)

    ppp_res = calculate_ppp_value(orig_price, era)

    m1, m2, m3 = st.columns(3)
    m1.metric("Korabeli ár mai értéken (USD)", f"${ppp_res['modern_usd']:,.0f}")
    m2.metric("Korabeli ár mai értéken (HUF)", f"{ppp_res['modern_huf']:,.0f} Ft".replace(",", " "))
    real_growth = round(modern_auction_usd / max(ppp_res["modern_usd"], 1), 1)
    m3.metric("Reál értéknövekedés (Aukció / PPP)", f"{real_growth}x", delta="Sztárság-prémium")

    fig = go.Figure(data=[
        go.Bar(name="Korabeli ár mai vásárlóerőn (USD)", x=["Érték-összehasonlítás"], y=[ppp_res["modern_usd"]], marker_color="#636EFA"),
        go.Bar(name="Mai piaci / aukciós ár (USD)", x=["Érték-összehasonlítás"], y=[modern_auction_usd], marker_color="#00CC96"),
    ])
    fig.update_layout(barmode="group", yaxis_type="log", yaxis_title="USD (logaritmikus skála)", height=380)
    st.plotly_chart(fig, use_container_width=True)
