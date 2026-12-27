import json
import urllib.parse
import requests
from pydantic import BaseModel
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

def fetch_wikimedia_artworks(artist_name: str, limit: int = 6) -> list:
    url = "https://wikimedia.org"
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
            desc = meta.get("ObjectName", {}).get("value") or page_data.get("title", "").replace("File:", "").rsplit(".", 1)[0]
            date = meta.get("DateTimeOriginal", {}).get("value", "Ismeretlen év")
            date = date.split("<")[0].strip() if "<" in date else date
            if thumb_url:
                items.append({
                    "title": desc[:100],
                    "date": date[:30],
                    "source": "Wikimedia Commons / Közgyűjtemény",
                    "image_url": thumb_url,
                    "page_url": ii.get("descriptionurl", "")
                })
        return items
    except Exception:
        return []

def build_catalog_search_link(source_name: str, artist_name: str, artwork_title: str) -> str:
    """
    Közvetlen, működő keresési URL generálása az aukciósházak és múzeumok valódi keresőmotorjaira.
    """
    src = source_name.lower()
    clean_title = artwork_title.split("(")[0].strip()
    
    # Külön kódoljuk a művész nevét és a teljes keresést
    artist_encoded = urllib.parse.quote_plus(artist_name)
    full_encoded = urllib.parse.quote_plus(f"{artist_name} {clean_title}")

    if "kieselbach" in src:
        # A Kieselbach Galéria saját keresője (nem blokkolja a Google)
        return f"https://kieselbach.hu{artist_encoded}"
    elif "virág judit" in src:
        # A Virág Judit Galéria saját keresője
        return f"https://viragjuditgaleria.hu{artist_encoded}"
    elif "nemzeti galéria" in src or "mng" in src:
        # Magyar Nemzeti Galéria gyűjteményi kereső
        return f"https://mng.hu{full_encoded}"
    elif "louvre" in src:
        # Louvre hivatalos gyűjteményi adatbázis
        return f"https://louvre.fr{full_encoded}"
    elif "sotheby" in src:
        return f"https://sothebys.com{full_encoded}"
    elif "christie" in src:
        return f"https://christies.com{full_encoded}"
    else:
        # Szabványos Google keresés teljes /search?q= útvonallal
        return f"https://google.com{full_encoded}+{urllib.parse.quote_plus(source_name)}"

# --- PYDANTIC SÉMA A HIBAMENTES JSON KIMENETHEZ ---
class NotableWork(BaseModel):
    title: str
    year: str
    institution_or_auction: str
    category: str
    market_note: str

class ArtistDossier(BaseModel):
    style_and_context: str
    oeuvre_size: str
    stardom_index: str
    pricing_and_ppp: str
    collector_trivia: str
    notable_works: list[NotableWork]

def analyze_artist_with_gemini(api_key: str, artist_name: str, selected_model: str = "gemini-3.5-flash-lite") -> dict:
    client = genai.Client(api_key=api_key)
    prompt = f"""
    Te egy művészettörténész és műkereskedelmi (aukciós) elemző szakértő vagy.
    Elemezd az alábbi művészt magyar nyelven, tömören, adatokkal alátámasztva: **{artist_name}**

    Töltsd ki az alábbi mezőket:
    1. `style_and_context`: Irányzat, legfőbb újítás, és a legközelebbi magyar vagy nemzetközi művészettörténeti párhuzam.
    2. `oeuvre_size`: Becsült összes fennmaradt alkotás száma (festmények, grafikák, szobrok külön bontva).
    3. `stardom_index`: Saját korában elért státusz (X / 10) konkrét példával, valamint mai kanonizált sztárság (Y / 10).
    4. `pricing_and_ppp`: Tipikus korabeli eladási ár (eredeti pénznemben és évszámmal), mai vásárlóerő-egyenérték (PPP alapon Ft/USD-ben), és mai piaci/aukciós árszint.
    5. `collector_trivia`: Egy kevéssé ismert, izgalmas tény a művész piacáról vagy alkotói módszeréről.
    6. `notable_works`: 4-5 jellegzetes, valódi mű listája!
       - Magyar művésznél kötelezően legyen benne a 'Magyar Nemzeti Galéria', valamint a 'Virág Judit Galéria' vagy 'Kieselbach Galéria' aukciós tétele!
       - Nemzetközi művésznél híres múzeum (pl. 'Louvre', 'MoMA', 'Van Gogh Museum') és nagy aukciósház ('Sotheby's', 'Christie's') szerepeljen!
       - A `category` mező pontosan "Múzeumi főmű" vagy "Aukciós tétel" legyen.
    """

    models_to_try = [selected_model, "gemini-3.5-flash-lite"]
    last_err = None
    for m in dict.fromkeys(models_to_try):
        try:
            resp = client.models.generate_content(
                model=m,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.2,
                    response_mime_type="application/json",
                    response_schema=ArtistDossier,
                ),
            )
            data = json.loads(resp.text)
            
            # Szépen formázott Markdown összeállítása a mezőkből
            report_md = f"""
### 1. Stílus, Trend & Történelmi Kontextus
{data.get('style_and_context', '')}

### 2. Életmű Mérete (Hány műve ismert?)
{data.get('oeuvre_size', '')}

### 3. Korabeli Sztárság-Index (1–10 skála)
{data.get('stardom_index', '')}

### 4. Korabeli Árazás vs. Mai Érték (PPP & Aukciós rekord)
{data.get('pricing_and_ppp', '')}

### 5. Kinek ajánlott / Gyűjtői érdekesség
{data.get('collector_trivia', '')}
            """
            
            works = data.get("notable_works", [])
            for work in works:
                work["search_url"] = build_catalog_search_link(
                    work.get("institution_or_auction", ""),
                    artist_name,
                    work.get("title", "")
                )
                
            return {
                "report_markdown": report_md,
                "notable_works": works
            }
        except Exception as e:
            last_err = e
            continue
    raise RuntimeError(f"Gemini API hiba: {last_err}")
