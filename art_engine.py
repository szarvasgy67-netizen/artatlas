import time
import urllib.parse
import requests
from google import genai
from google.genai import types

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

def get_catalog_links(artist_name: str) -> dict:
    """
    Közvetlen találati listákra mutató linkek generálása.
    A Virág Judit Galériánál Google site-keresést használunk, hogy azonnal kilistázza az összes festményt.
    """
    clean_name = artist_name.strip()
    q = urllib.parse.quote_plus(clean_name)
    
    # Kifejezetten a Virág Judit Galéria oldalán belüli összes találat listázása
    vj_site_query = urllib.parse.quote_plus(f'site:viragjuditgaleria.hu "{clean_name}"')

    return {
        "mng": urllib.parse.urlunparse(("https", "mng.hu", "/", "", f"s={q}", "")),
        "virag_judit": urllib.parse.urlunparse(("https", "google.com", "/search", "", f"q={vj_site_query}", "")),
        "louvre": urllib.parse.urlunparse(("https", "collections.louvre.fr", "/en/recherche", "", f"q={q}", "")),
        "sothebys": urllib.parse.urlunparse(("https", "sothebys.com", "/en/search", "", f"query={q}", "")),
        "christies": urllib.parse.urlunparse(("https", "christies.com", "/en/results", "", f"keyword={q}", "")),
    }


def fetch_wikimedia_artworks(artist_name: str, limit: int = 8) -> list:
    """
    Élő lekérdezés a Wikimedia Commons nyílt API-jából (MNG, Louvre és más közgyűjtemények képei).
    """
    url = urllib.parse.urlunparse(("https", "commons.wikimedia.org", "/w/api.php", "", "", ""))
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
    """
    Művészettörténeti és műkereskedelmi elemzés magyar nyelven.
    """
    client = genai.Client(api_key=api_key)
    prompt = f"""
    Te egy művészettörténész és műkereskedelmi (aukciós) elemző szakértő vagy.
    Elemezd az alábbi művészt (legyen magyar vagy nemzetközi): **{artist_name}**

    Válaszolj pontosan az alábbi 5 pontban, tömören, adatokkal alátámasztva, magyar nyelven:

    ### 1. Stílus, Trend & Történelmi Kontextus
    - Melyik irányzathoz/trendhez tartozik, és mi volt a legfőbb újítása?
    - Ki a legközelebbi magyar vagy nemzetközi művészettörténeti párhuzama?

    ### 2. Életmű Mérete (Hány műve ismert?)
    - Becsült összes fennmaradt alkotás száma (festmények, grafikák, szobrok külön bontva, ha releváns).

    ### 3. Korabeli Sztárság-Index (1–10 skála)
    - **Saját korában elért státusz (X / 10):** Mennyire volt ünnepelt sztár vagy mellőzött a kortársai között? (Konkrét példával).
    - **Mai kanonizált sztárság (Y / 10):** Mennyire számít ma „blue-chip” (csúcs) művésznek?

    ### 4. Korabeli Árazás vs. Mai Érték (PPP & Aukciós rekord)
    - **Tipikus eladási ár a saját életében:** (eredeti pénznemben és évszámmal).
    - **Mai vásárlóerő-egyenérték (PPP alapon):** Mennyit ért az akkori összeg mai forintban/dollárban?
    - **Mai piaci/aukciós árszint:** Mennyiért kelnek el ma a művei?

    ### 5. Kinek ajánlott / Gyűjtői érdekesség
    - Egy kevéssé ismert, izgalmas tény a művész piacáról vagy alkotói módszeréről.
    """

    models_to_try = [
        selected_model,
        "gemini-3.8-flash",
        "gemini-3.5-flash-lite",
    ]
    last_err = None
    for m in dict.fromkeys(models_to_try):
        try:
            resp = client.models.generate_content(
                model=m,
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.3),
            )
            return resp.text
        except Exception as e:
            last_err = e
            time.sleep(1.0)
            continue
    raise RuntimeError(f"Gemini API hiba: {last_err}")

