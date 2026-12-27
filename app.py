import json
import re
import time
import unicodedata
import urllib.parse
import requests

HISTORICAL_PPP_TO_2026_USD = {
    "1870–1890 Francia Frank (FRF)": 6.5,
    "1890–1914 Osztrák-Magyar Korona (KR)": 5.2,
    "1920–1939 Magyar Pengő (P)": 4.8,
    "1900–1920 Amerikai Dollár (USD)": 36.0,
    "1950–1970 Amerikai Dollár (USD)": 11.5,
    "1980–1995 Amerikai Dollár (USD)": 3.1,
}

USD_TO_HUF = 365.0

def calculate_ppp_value(original_amount: float, era_currency: str) -> dict:
    multiplier = HISTORICAL_PPP_TO_2026_USD.get(era_currency, 1.0)
    modern_usd = original_amount * multiplier
    modern_huf = modern_usd * USD_TO_HUF
    return {
        "multiplier": multiplier,
        "modern_usd": round(modern_usd, 2),
        "modern_huf": round(modern_huf, 0),
    }

def slugify_artist(name: str) -> str:
    normalized = unicodedata.normalize("NFKD", name.strip().lower())
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")

def build_url(host: str, path_parts: list, query_params: dict = None) -> str:
    clean_host = host.replace("https://", "").replace("http://", "").strip("/")
    path = "/" + "/".join(p.strip("/") for p in path_parts if p)
    if path_parts and path_parts[-1].endswith("/"):
        path += "/"
    query = urllib.parse.urlencode(query_params) if query_params else ""
    return urllib.parse.urlunparse(("https", clean_host, path, "", query, ""))

def get_catalog_links(artist_name: str) -> dict:
    clean_name = artist_name.strip()
    slug = slugify_artist(clean_name)

    return {
        "mng": build_url("en.mng.hu", ["artworks", ""], {"artwork_author": slug}),
        "virag_judit": build_url("https://google.com", ["search"], {"q": f'site:viragjuditgaleria.hu "{clean_name}"'}),
        "louvre": build_url("collections.louvre.fr", ["en", "recherche"], {"q": clean_name}),
        "sothebys": build_url("https://google.com", ["search"], {"q": f'site:sothebys.com "{clean_name}"'}),
        "christies": build_url("https://google.com", ["search"], {"q": f'site:christies.com "{clean_name}"'}),
    }

def fetch_wikipedia_bio(artist_name: str) -> str:
    headers = {"User-Agent": "ArtAtlaszApp/1.0 (contact@example.com)"}
    snippets = []
    for lang in ["hu", "en"]:
        url = build_url(f"{lang}.wikipedia.org", ["w", "api.php"])
        params = {
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrsearch": f'"{artist_name.strip()}"',
            "gsrlimit": 1,
            "prop": "extracts",
            "exintro": True,
            "explaintext": True,
        }
        try:
            r = requests.get(url, params=params, headers=headers, timeout=5)
            pages = r.json().get("query", {}).get("pages", {})
            for p in pages.values():
                extract = p.get("extract", "").strip()
                if extract:
                    snippets.append(f"[{lang.upper()} Wikipédia]: {extract[:1000]}")
        except Exception:
            continue
    return "\n\n".join(snippets)

def fetch_wikimedia_artworks(artist_name: str, limit: int = 8) -> list:
    url = build_url("commons.wikimedia.org", ["w", "api.php"])
    headers = {"User-Agent": "ArtAtlaszApp/1.0 (contact@example.com)"}
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": f'filetype:bitmap "{artist_name}" painting OR festmény',
        "gsrnamespace": 6,
        "gsrlimit": limit,
        "prop": "imageinfo",
        "iiprop": "url|extmetadata",
        "iiurlwidth": 600,
    }
    try:
        r = requests.get(url, params=params, headers=headers, timeout=8)
        r.raise_for_status()
        data = r.json()
        pages = data.get("query", {}).get("pages", {})
        items = []
        for page_id, page_data in pages.items():
            ii = page_data.get("imageinfo", [{}])[0]
            thumb_url = ii.get("thumburl") or ii.get("url")
            meta = ii.get("extmetadata", {})
            desc = (
                meta.get("ObjectName", {}).get("value")
                or page_data.get("title", "").replace("File:", "").rsplit(".", 1)[0]
            )
            date = meta.get("DateTimeOriginal", {}).get("value", "Ismeretlen év")
            date = date.split("<")[0].strip() if "<" in date else date
            if thumb_url:
                items.append({
                    "title": desc[:100],
                    "date": date[:30],
                    "image_url": thumb_url,
                    "page_url": ii.get("descriptionurl", ""),
                })
        return items
    except Exception:
        return []
def analyze_artist_with_gemini(api_key: str, artist_name: str, selected_model: str = "gemini-3.8-flash") -> str:
    clean_key = api_key.strip().strip('"').strip("'")
    wiki_context = fetch_wikipedia_bio(artist_name)
    
    context_block = (
        f"HITELES ÉLETRAJZI FORRÁS (Wikipédia):\n{wiki_context}"
        if wiki_context
        else "Nincs közvetlen Wikipédia-szócikk, támaszkodj kizárólag a biztos művészettörténeti ismereteidre."
    )

    prompt = f"""
    Te egy szakértő művészettörténész és műkereskedelmi elemző vagy.
    Elemezd az alábbi művészt: **{artist_name}**

    {context_block}

    STÍLUS ÉS PONTOSSÁGI SZABÁLYOK:
    - Írj természetes, folyamatos szakmai szöveget. SOHA ne hivatkozz belső szabályokra vagy arra, hogy mit miért hagysz ki!
    - Támaszkodj a fenti Wikipédia-forrás tényeire, ha elérhető. Nevezz meg minden fő alkotói területet és témát.
    - Nevezd meg a művész legfontosabb valós mérföldköveit (pl. Velencei Biennálé, Munkácsy-díj, Kossuth-díj, vezető galériák, múzeumi gyűjtemények).
    - Ha egy konkrét évszámban vagy darabszámban nem vagy biztos, egyszerűen ne írj évszámot, és adj általános jellemzést.

    Válaszolj pontosan az alábbi 5 pontban, tömören, magyar nyelven:

    ### 1. Stílus, Médium & Művészettörténeti Kontextus
    - Fő alkotói médiumok, kiemelt témák, irányzat és legfőbb formanyelvi újítás.
    - Legközelebbi magyar és nemzetközi művészettörténeti párhuzamok.

    ### 2. Életmű Jellege & Mérete
    - Az életmű felépítése (aktív kortárs vagy lezárt életmű, főbb sorozatok/korszakok, becsült nagyságrend).

    ### 3. Szakmai & Piaci Sztárság-Index (1–10 skála)
    *(Pontozási irányelv: 8–10 pont = kiemelt nemzeti vagy nemzetközi csúcsstátusz, Velencei Biennálé egyéni pavilon, MNG/Ludwig állandó jelenlét vagy 100M+ Ft aukciós rekord; 6–7 pont = elismert, stabil középnemzedéki vagy rétegművész; 1–5 pont = feltörekvő vagy lokális alkotó.)*
    - **Hazai / Regionális státusz (X / 10):** Konkrét díjakkal, múzeumokkal és galériákkal alátámasztva.
    - **Nemzetközi / Globális piaci státusz (Y / 10):** Nemzetközi biennálék, vásárok (Art Basel, Frieze) vagy külföldi gyűjtemények alapján.

    ### 4. Árazás, Értéknövekedés & Piaci Pozíció
    - **Klasszikus művésznél:** Korabeli eladási ár, mai vásárlóerő-egyenérték (PPP) és mai aukciós rekordok.
    - **Kortárs művésznél:** Jellemző elsődleges (galériás) és másodlagos (aukciós) ársáv nagyságrendje forintban/euróban, valamint az áremelkedés dinamikája.

    ### 5. Gyűjtői Érdekesség & Ajánlás
    - Egy konkrét alkotói/technikai sajátosság és egy tömör gyűjtői portfólió-ajánlás.
    """

    models_to_try = [selected_model, "gemini-3.8-flash", "gemini-3.5-flash-lite"]
    last_err = ""

    for m in dict.fromkeys(models_to_try):
        api_domain = "generativelanguage" + ".googleapis.com"
        url = build_url(api_domain, ["v1beta", "models", f"{m}:generateContent"])
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": clean_key,
        }
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.3},
        }
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=60)
            if resp.status_code == 200:
                data = resp.json()
                return data["candidates"][0]["content"]["parts"][0]["text"]
            else:
                last_err = f"HTTP {resp.status_code}: {resp.text}"
                time.sleep(0.8)
        except Exception as e:
            last_err = str(e)
            time.sleep(0.8)

    raise RuntimeError(f"Gemini API hiba: {last_err}")

def compare_three_artists_with_gemini(api_key: str, artists: list, selected_model: str = "gemini-3.8-flash") -> dict:
    clean_key = api_key.strip().strip('"').strip("'")
    valid_artists = [a.strip() for a in artists if a and a.strip()]

    prompt = f"""
    Te egy műkereskedelmi és művészettörténeti elemző vagy.
    Hasonlítsd össze az alábbi művészeket: {', '.join(valid_artists)}

    Válaszolj KIZÁRÓLAG egyetlen érvényes JSON objektummal (mindenféle markdown jelölés vagy magyarázó szöveg nélkül!), pontosan az alábbi szerkezetben:
    {{
      "stages": ["Pályakezdés", "Kiforrott korszak", "Intézményi áttörés", "5 éve", "Napjainkban (2026)"],
      "artists": [
        {{
          "name": "Művész neve",
          "value_huf":,
          "demand":,
          "trendiness": [4, 6, 8, 7, 8]
        }}
      ],
      "summary": "Rövid, 3-4 mondatos szakmai összegzés arról, miben különbözik a 3 művész piaci pályája, likviditása és gyűjtői potenciálja."
    }}

    SZABÁLYOK A SZÁMOKHOZ:
    - "value_huf": pontosan 5 darab egész szám (tipikus, közepes méretű főmű becsült akkori vagy mai reálértékű piaci ára forintban).
    - "demand": pontosan 5 darab szám 1 és 10 között (keresettség, piaci likviditás).
    - "trendiness": pontosan 5 darab szám 1 és 10 között (aktuális szakmai, kiállítási és művészettörténeti trendiség).
    """

    models_to_try = [selected_model, "gemini-3.8-flash", "gemini-3.5-flash-lite"]
    last_err = ""

    for m in dict.fromkeys(models_to_try):
        api_domain = "generativelanguage" + ".googleapis.com"
        url = build_url(api_domain, ["v1beta", "models", f"{m}:generateContent"])
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": clean_key,
        }
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.2},
        }
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=60)
            if resp.status_code == 200:
                raw_text = resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                raw_text = re.sub(r"^```json\s*|\s*```$", "", raw_text, flags=re.MULTILINE).strip()
                return json.loads(raw_text)
            else:
                last_err = f"HTTP {resp.status_code}: {resp.text}"
                time.sleep(0.8)
        except Exception as e:
            last_err = str(e)
            time.sleep(0.8)

    raise RuntimeError(f"Összehasonlító API hiba: {last_err}")
import streamlit as st
import plotly.graph_objects as go
from art_engine import (
    HISTORICAL_PPP_TO_2026_USD,
    calculate_ppp_value,
    get_catalog_links,
    fetch_wikimedia_artworks,
    analyze_artist_with_gemini,
    compare_three_artists_with_gemini,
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
st.caption("Élő múzeumi & Wikipédia adatbázis-lekérdezés + Gemini AI műkereskedelmi elemzés + Vásárlóerő-paritás (PPP) kalkulátor")

tab1, tab2, tab3 = st.tabs([
    "🖼️ Művészprofil, Sztárság & Élő Galéria",
    "💱 Korabeli Ár ➔ Mai PPP Kalkulátor",
    "📈 3 Művész Összevetése (Vonaldiagram)"
])

# --- 1. FÜL: MŰVÉSZPROFIL ÉS ÉLŐ GALÉRIA ---
with tab1:
    col_search, col_btn = st.columns([4, 1])
    with col_search:
        artist_query = st.text_input(
            "Művész neve (magyar vagy nemzetközi):",
            placeholder="Pl.: Cseke Szilárd, Soós Nóra, Berény Róbert, Gustav Klimt..."
        )
    with col_btn:
        st.write("")
        st.write("")
        search_clicked = st.button("🔍 Elemzés indítása", type="primary", use_container_width=True)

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

# --- 3. FÜL: 3 MŰVÉSZ ÖSSZEVETÉSE VONALDIAGRAMON ---
with tab3:
    st.subheader("📈 3 Művész Összehasonlítása: Érték, Keresettség & Trendiség")
    st.markdown("Adj meg 3 művészt (kortársakat vagy klasszikusokat vegyesen), és vesd össze a piaci görbéjüket!")

    a1, a2, a3 = st.columns(3)
    with a1:
        artist_1 = st.text_input("1. Művész:", value="Cseke Szilárd")
    with a2:
        artist_2 = st.text_input("2. Művész:", value="Soós Nóra")
    with a3:
        artist_3 = st.text_input("3. Művész:", value="Haász Katalin")

    compare_clicked = st.button("📊 Összehasonlító grafikonok generálása", type="primary")

    if compare_clicked:
        artists_list = [artist_1.strip(), artist_2.strip(), artist_3.strip()]
        if not any(artists_list):
            st.warning("Adj meg legalább két művészt az összehasonlításhoz!")
        elif not api_key or not api_key.strip():
            st.error("Add meg a Gemini API kulcsodat a bal oldali sávban!")
        else:
            with st.spinner("Piaci görbék és trendadatok elemzése..."):
                try:
                    comp_data = compare_three_artists_with_gemini(api_key, artists_list, selected_model)
                    stages = comp_data["stages"]
                    colors = ["#636EFA", "#EF553B", "#00CC96"]

                    st.info(f"**Szakmai összegzés:** {comp_data.get('summary', '')}")

                    # 1. Vonaldiagram: Érték (HUF)
                    fig_val = go.Figure()
                    for idx, art in enumerate(comp_data["artists"]):
                        fig_val.add_trace(go.Scatter(
                            x=stages,
                            y=art["value_huf"],
                            mode="lines+markers",
                            name=art["name"],
                            line=dict(width=3, color=colors[idx % len(colors)]),
                            marker=dict(size=9)
                        ))
                    fig_val.update_layout(
                        title="💰 Becsült piaci érték alakulása (HUF, logaritmikus skála)",
                        yaxis_type="log",
                        yaxis_title="Forint (HUF)",
                        hovermode="x unified",
                        height=360
                    )
                    st.plotly_chart(fig_val, use_container_width=True)

                    col_g1, col_g2 = st.columns(2)

                    # 2. Vonaldiagram: Keresettség (1-10)
                    with col_g1:
                        fig_dem = go.Figure()
                        for idx, art in enumerate(comp_data["artists"]):
                            fig_dem.add_trace(go.Scatter(
                                x=stages,
                                y=art["demand"],
                                mode="lines+markers",
                                name=art["name"],
                                line=dict(width=3, color=colors[idx % len(colors)]),
                                marker=dict(size=8)
                            ))
                        fig_dem.update_layout(
                            title="🔥 Keresettség & Piaci Likviditás (1–10)",
                            yaxis=dict(range=[0, 10.5]),
                            yaxis_title="Pontszám (1–10)",
                            hovermode="x unified",
                            height=340
                        )
                        st.plotly_chart(fig_dem, use_container_width=True)

                    # 3. Vonaldiagram: Trendiség (1-10)
                    with col_g2:
                        fig_trd = go.Figure()
                        for idx, art in enumerate(comp_data["artists"]):
                            fig_trd.add_trace(go.Scatter(
                                x=stages,
                                y=art["trendiness"],
                                mode="lines+markers",
                                name=art["name"],
                                line=dict(width=3, color=colors[idx % len(colors)]),
                                marker=dict(size=8)
                            ))
                        fig_trd.update_layout(
                            title="🚀 Trendiség & Kurátori Figyelem (1–10)",
                            yaxis=dict(range=[0, 10.5]),
                            yaxis_title="Pontszám (1–10)",
                            hovermode="x unified",
                            height=340
                        )
                        st.plotly_chart(fig_trd, use_container_width=True)
                    st.divider()
                    st.subheader("🧭 Hogyan értelmezd a grafikonokat?")
                    
                    m_col1, m_col2, m_col3 = st.columns(3)
                    with m_col1:
                        st.markdown("**💰 Medián Piaci Érték (HUF)**")
                        st.caption(
                            "A művész leggyakrabban forgó, tipikus munkáinak jellemző árát mutatja "
                            "(nem a ritka aukciós csúcsrekordokat). A logaritmikus skála miatt egy "
                            "kortárs (milliós) és egy klasszikus (százmilliós) pálya is egyszerre átlátható."
                        )
                    with m_col2:
                        st.markdown("**🔥 Keresettség & Likviditás (1–10)**")
                        st.caption(
                            "Azt jelzi, milyen gyorsan és könnyen talál gazdára egy mű a piacon. "
                            "A magas érték erős gyűjtői bázist, rendszeres galériás eladásokat vagy "
                            "élénk aukciós licitharcot jelent."
                        )
                    with m_col3:
                        st.markdown("**🚀 Trendiség & Kurátori Figyelem (1–10)**")
                        st.caption(
                            "A szakmai láthatóságot méri: múzeumi kiállítások, biennálék, szakirodalmi "
                            "jelenlét és az aktuális művészettörténeti kánonban betöltött szerep alapján."
                        )

                except Exception as e:
                    st.error(f"Hiba az összehasonlítás közben: {e}")
