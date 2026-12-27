# --- 1. FÜL: MŰVÉSZPROFIL ÉS ÉLŐ GALÉRIA ---
with tab1:
    if search_clicked and artist_query.strip():
        col_left, col_right = st.columns([3, 2])

        with col_left:
            st.subheader(f"📖 Műkereskedelmi & Történeti Dosszié: {artist_query}")
            if not api_key:
                st.error("Add meg a Gemini API kulcsodat a bal oldali sávban!")
                ai_data = None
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
