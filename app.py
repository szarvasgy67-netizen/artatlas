import streamlit as st
import plotly.graph_objects as go
from art_engine import (
    HISTORICAL_PPP_TO_2026_USD,
    calculate_ppp_value,
    fetch_wikimedia_artworks,
    analyze_artist_with_gemini,
)

st.set_page_config(page_title="Art-Atlasz & PPP Katalógus", page_icon="🎨", layout="wide")

with st.sidebar:
    st.header("🎨 Art-Atlasz Beállítások")
    default_key = st.secrets.get("GEMINI_API_KEY", "")
    api_key = st.text_input("Google Gemini API Kulcs", value=default_key, type="password")

    selected_model = st.selectbox(
        "AI Modell:",
        ["gemini-3.5-flash-lite", "gemini-4-hydrogen", "gemini-4-neon"]
    )

    st.divider()
    st.subheader("⚡ Gyorsválasztó (Magyar & Nemzetközi)")
    preset_artists = [
        "Székely Bertalan",
        "Csontváry Kosztka Tivadar",
        "Munkácsy Mihály",
        "Rippl-Rónai József",
        "Moholy-Nagy László",
        "Claude Monet",
        "Vincent van Gogh",
        "Gustav Klimt",
        "Jean-Michel Basquiat"
    ]
    chosen_preset = st.selectbox("Válassz a listából vagy írj be bárkit:", ["— Egyéni keresés —"] + preset_artists)

st.title("🏛️ Magyar & Nemzetközi Művészeti Katalógus (PPP & Sztárság Motor)")
st.caption("Élő múzeumi adatbázis-lekérdezés + Gemini AI műkereskedelmi elemzés + Vásárlóerő-paritás (PPP) kalkulátor")

col_search, col_btn = st.columns([4, 1])
with col_search:
    default_query = "" if chosen_preset == "— Egyéni keresés —" else chosen_preset
    artist_query = st.text_input(
        "Művész neve (magyar vagy nemzetközi):",
        value=default_query,
        placeholder="Pl.: Szinyei Merse Pál, Egon Schiele, Frida Kahlo..."
    )
with col_btn:
    st.write("")
    st.write("")
    search_clicked = st.button("🔍 Elemzés indítása", type="primary", use_container_width=True)

tab1, tab2 = st.tabs(["🖼️ Művészprofil, Sztárság & Élő Galéria", "💱 Korabeli Ár ➔ Mai PPP Kalkulátor"])

# --- 1. FÜL: MŰVÉSZPROFIL ÉS ÉLŐ GALÉRIA ---
with tab1:
    if search_clicked and artist_query.strip():
        col_left, col_right = st.columns([3, 2])

        with col_left:
            st.subheader(f"📖 Műkereskedelmi & Történeti Dosszié: {artist_query}")
            if not api_key:
                st.error("Add meg a Gemini API kulcsodat a bal oldali sávban!")
            else:
                with st.spinner("Életmű, sztárság és kulcsművek elemzése..."):
                    try:
                        ai_data = analyze_artist_with_gemini(api_key, artist_query.strip(), selected_model)
                        st.markdown(ai_data.get("report_markdown", ""))

                        # --- JELLEGZETES MŰVEK (MNG, Virág Judit, Kieselbach / Louvre, Sotheby's, Christie's) ---
                        works = ai_data.get("notable_works", [])
                        if works:
                            st.divider()
                            st.subheader("🏛️ Jellegzetes Művek & Aukciós Referenciák")
                            for w in works:
                                with st.container(border=True):
                                    c_info, c_link = st.columns([4, 1])
                                    with c_info:
                                        badge = "🏛️" if "múzeum" in w.get("category", "").lower() else "🔨"
                                        st.markdown(f"**{badge} {w.get('title')}** ({w.get('year')})")
                                        st.caption(f"**Forrás:** {w.get('institution_or_auction')} | {w.get('market_note')}")
                                    with c_link:
                                        st.link_button("Katalógus ↗", w.get("search_url", "#"), use_container_width=True)

                    except Exception as e:
                        st.error(f"Hiba az AI elemzés közben: {e}")

        with col_right:
            st.subheader("🖼️ Élő Múzeumi Galéria (Wikimedia / Közgyűjtemények)")
            with st.spinner("Festmények betöltése a közgyűjteményekből..."):
                wiki_arts = fetch_wikimedia_artworks(artist_query.strip(), limit=6)
                st.metric("Betöltött reprodukciók", f"{len(wiki_arts)} db")

                if wiki_arts:
                    for art in wiki_arts:
                        with st.container(border=True):
                            st.image(art["image_url"], use_container_width=True)
                            st.markdown(f"**{art['title']}**")
                            st.caption(f"Év: {art['date']} | [Forrás megnyitása]({art['page_url']})")
                else:
                    st.info("Ehhez a kereséshez nem találtunk szabadon felhasználható képet a Wikimedia adatbázisában. Használd a bal oldali katalógusgombokat a múzeumi és aukciós találatokhoz!")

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
