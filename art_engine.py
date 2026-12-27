import json
import urllib.parse
import requests
import pandas as pd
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
    """
    Élő lekérdezés a Wikimedia Commons nyílt API-jából.
    Kiválóan működik magyar festőkre (MNG gyűjtemény) és nemzetközi mesterekre (Louvre, stb.) is!
    """
    url = "https://wikimedia.org"
    headers = {"User-Agent": "ArtAtlaszApp/1.0 (contact@example.com)"}
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": f'filetype:bitmap "{artist_name}" painting OR festmény',
        "gsrnamespace": 6,  # File namespace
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
            # HTML tagek tisztítása a dátumból, ha van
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
    """Közvetlen keresési URL generálása a megadott múzeum vagy aukciósház oldalára."""
    query = urllib.parse.quote(f"{artist_name} {artwork_title}")
    src = source_name.lower()
    if "virág judit" in src:
        return f"https://viragjuditgaleria.hu{urllib.parse.quote(artist_name)}"
    elif "kieselbach" in src:
        return f"https://kieselbach.hu{urllib.parse.quote(artist_name)}"
    elif "nemzeti galéria" in src or "mng" in src:
        return f"https://mng.hu{query}"
    elif "louvre" in src:
        return f"https://louvre.fr{query}"
    elif "sotheby" in src:
        return f"https://sothebys.com{query}"
    elif "christie" in src:
        return f"https://christies.com{query}"
    else:
        return f"https://google.com{query}"

def analyze_artist_with_gemini(api_key: str, artist_name: str, selected_model: str = "gemini-3.5-flash-lite") -> dict:
    """
    Visszaadja a szöveges elemzést ÉS egy strukturált listát a jellegzetes művekről
    (MNG, Virág Judit, Kieselbach, illetve Louvre, Sotheby's, Christie's fókusszal).
    """
    client = genai.Client(api_key=api_key)
    prompt = f"""
    Te egy művészettörténész és műkereskedelmi (aukciós) elemző szakértő vagy.
    Elemezd az alábbi művészt: **{artist_name}**

    A válaszodat KIZÁRÓLAG érvényes JSON formátumban add vissza az alábbi struktúrában (ne használj markdown ```json blokkot, csak a nyers JSON-t):
    {{
        "report_markdown": "Ide írd a részletes, 5 pontos magyar nyelvű elemzést (1. Stílus & Párhuzam, 2. Életmű mérete, 3. Korabeli Sztárság-Index 1-10, 4. Korabeli Árazás vs. Mai PPP & Aukciós rekord, 5. Gyűjtői érdekesség) szépen formázott Markdownban.",
        "notable_works": [
            {{
                "title": "Mű címe (magyarul, és zárójelben az eredeti/angol cím)",
                "year": "Készítés éve (pl. 1867)",
                "institution_or_auction": "Hol található vagy hol aukcionálták? (Magyar művésznél kötelezően a 'Magyar Nemzeti Galéria', 'Virág Judit Galéria' vagy 'Kieselbach Galéria' egyikét jelöld meg! Nemzetközi művésznél híres múzeumot pl. 'Louvre', 'MoMA', 'Van Gogh Museum' vagy 'Sotheby's', 'Christie's' aukciósházat!)",
                "category": "Múzeumi főmű" vagy "Aukciós tétel",
                "market_note": "Rövid megjegyzés (pl. MNG törzsanyag, vagy aukciós leütési ár / rekord)"
            }}
        ]
    }}
    Fontos: A `notable_works` listában 4-5 jellegzetes, valódi művet sorolj fel! Magyar művésznél legyen benne múzeumi (MNG) és hazai aukciós (Virág Judit / Kieselbach) példa is. Nemzetközi művésznél múzeumi (pl. Louvre) és nagy nemzetközi aukciós (Sotheby's / Christie's) példa is.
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
                    response_mime_type="application/json"
                ),
            )
            parsed = json.loads(resp.text)
            # Keresőlinkek hozzáfűzése minden műhöz
            for work in parsed.get("notable_works", []):
                work["search_url"] = build_catalog_search_link(
                    work.get("institution_or_auction", ""),
                    artist_name,
                    work.get("title", "")
                )
            return parsed
        except Exception as e:
            last_err = e
            continue
    raise RuntimeError(f"Gemini API hiba: {last_err}")
