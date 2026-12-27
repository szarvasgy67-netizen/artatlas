import requests
import pandas as pd
from google import genai
from google.genai import types

# Korabeli pénznemek -> 2026-os USD vásárlóerő-szorzó (történelmi PPP közelítés)
HISTORICAL_PPP_TO_2026_USD = {
    "1870–1890 Francia Frank (FRF)": 6.5,       # 1 aranyfrank ~ 6.5 mai USD vásárlóerőben
    "1890–1914 Osztrák-Magyar Korona (KR)": 5.2, # 1 bécsi korona ~ 5.2 mai USD
    "1920–1939 Magyar Pengő (P)": 4.8,          # 1 pengő ~ 4.8 mai USD
    "1900–1920 Amerikai Dollár (USD)": 36.0,    # 1 USD 1910-ben ~ 36 mai USD
    "1950–1970 Amerikai Dollár (USD)": 11.5,    # 1 USD 1960-ban ~ 11.5 mai USD
    "1980–1995 Amerikai Dollár (USD)": 3.1,     # 1 USD 1985-ben ~ 3.1 mai USD
}

USD_TO_HUF = 365.0  # Tájékoztató árfolyam a magyar forintosításhoz

def calculate_ppp_value(original_amount: float, era_currency: str) -> dict:
    """Kiszámolja a korabeli ár mai vásárlóerő-értékét USD-ben és HUF-ban."""
    multiplier = HISTORICAL_PPP_TO_2026_USD.get(era_currency, 1.0)
    modern_usd = original_amount * multiplier
    modern_huf = modern_usd * USD_TO_HUF
    return {
        "multiplier": multiplier,
        "modern_usd": round(modern_usd, 2),
        "modern_huf": round(modern_huf, 0),
    }

def fetch_live_museum_artworks(artist_name: str, limit: int = 6) -> dict:
    """
    Élő lekérdezés az Art Institute of Chicago nyílt API-jából (nincs szükség API kulcsra).
    Visszaadja a találatok teljes számát és a képpel rendelkező művek listáját.
    """
    url = "https://artic.edu"
    params = {
        "q": artist_name,
        "limit": limit,
        "fields": "id,title,artist_display,date_display,medium_display,image_id,style_title"
    }
    try:
        r = requests.get(url, params=params, timeout=8)
        r.raise_for_status()
        data = r.json()
        total_found = data.get("pagination", {}).get("total", 0)
        items = []
        for art in data.get("data", []):
            img_id = art.get("image_id")
            img_url = f"https://artic.edu{img_id}/full/600,/0/default.jpg" if img_id else None
            items.append({
                "title": art.get("title", "Ismeretlen cím"),
                "artist": art.get("artist_display", artist_name),
                "date": art.get("date_display", "Ismeretlen év"),
                "medium": art.get("medium_display", "Ismeretlen technika"),
                "style": art.get("style_title", "Nincs megadva"),
                "image_url": img_url
            })
        return {"total_in_collection": total_found, "artworks": items}
    except Exception as e:
        return {"total_in_collection": 0, "artworks": [], "error": str(e)}

def analyze_artist_with_gemini(api_key: str, artist_name: str, selected_model: str = "gemini-4-hydrogen") -> str:
    """
    Dinamikus művészettörténeti, életmű-becslési, korabeli sztárság- és PPP-árazási elemzés.
    """
    client = genai.Client(api_key=api_key)
    prompt = f"""
    Te egy művészettörténész és műkereskedelmi (aukciós) elemző szakértő vagy.
    Elemezd az alábbi művészt (legyen magyar vagy nemzetközi): **{artist_name}**

    Válaszolj pontosan az alábbi 5 pontban, tömören, adatokkal alátámasztva, magyar nyelven:

    ### 1. Stílus, Trend & Történelmi Kontextus
    - Melyik irányzathoz/trendhez tartozik, és mi volt a legfőbb újítása?
    - Ha nemzetközi művész: ki a legközelebbi **magyar művészettörténeti párhuzama** (és fordítva, ha magyar, ki a nemzetközi párja)?

    ### 2. Életmű Mérete (Hány műve ismert?)
    - Becsült összes fennmaradt alkotás száma (festmények, grafikák, szobrok külön bontva, ha releváns).

    ### 3. Korabeli Sztárság-Index (1–10 skála)
    - **Saját korában elért státusz (X / 10):** Mennyire volt ünnepelt sztár vagy mellőzött a kortársai között? (Konkrét példával: szalon-sikerek, mecénások vagy éhezés).
    - **Mai kanonizált sztárság (Y / 10):** Mennyire számít ma „blue-chip” (csúcs) művésznek?

    ### 4. Korabeli Árazás vs. Mai Érték (PPP & Aukciós rekord)
    - **Tipikus eladási ár a saját életében:** (eredeti pénznemben és évszámmal, pl. 1885-ben 500 frank).
    - **Mai vásárlóerő-egyenérték (PPP alapon):** Mennyit ért az akkori összeg mai forintban/dollárban?
    - **Mai piaci/aukciós árszint:** Mennyiért kelnek el ma a művei (ha magánkézbe kerülnek)?

    ### 5. Kinek ajánlott / Gyűjtői érdekesség
    - Egy kevéssé ismert, izgalmas tény a művész piacáról vagy alkotói módszeréről.
    """

    models_to_try = [selected_model]
    for fb in ["gemini-4-hydrogen", "gemini-3.5-flash-lite"]:
        if fb not in models_to_try:
            models_to_try.append(fb)

    last_err = None
    for m in models_to_try:
        try:
            resp = client.models.generate_content(
                model=m,
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.3),
            )
            return resp.text
        except Exception as e:
            last_err = e
            continue
    raise RuntimeError(f"Gemini API hiba: {last_err}")
