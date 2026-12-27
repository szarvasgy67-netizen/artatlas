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
        "virag_judit": build_url("viragjuditgaleria.hu", ["hu", "muvesz", slug, ""]),
        "louvre": build_url("collections.louvre.fr", ["en", "recherche"], {"q": clean_name}),
        "sothebys": build_url("https://google.com", ["search"], {"q": f'site:sothebys.com "{clean_name}"'}),
        "christies": build_url("https://google.com", ["search"], {"q": f'site:christies.com "{clean_name}"'}),

    }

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
    
    prompt = f"""
    Te egy szigorú, tényalapú művészettörténész és műkereskedelmi elemző vagy.
    Elemezd az alábbi művészt: **{artist_name}**
    FONTOS SZABÁLYOK: Csak olyan életrajzi adatot, díjat, galériát vagy kiállítást írj le, amiben 100%-ig biztos vagy. Ha egy adatot nem tudsz pontosan, inkább hagyd ki, ne tippelj!

    Válaszolj pontosan az alábbi 5 pontban, tömören, magyar nyelven:

    ### 1. Stílus, Médium & Művészettörténeti Kontextus
    - Fő alkotói médiumok (ha több területen is jelentős, pl. egyszerre festő és installációművész, mindkettőt és a legismertebb témáit is nevezd meg!), irányzat és legfőbb formanyelvi újítás.
    - Legközelebbi magyar és nemzetközi művészettörténeti párhuzamok.

    ### 2. Életmű Mérete & Jellege
    - Becsült ismert művek száma médiumonként bontva (jelezve, ha élő, aktív alkotóról van szó).

    ### 3. Szakmai & Piaci Sztárság-Index (1–10 skála)
    *(Élő kortárs művésznél az intézményi validációt — Velencei Biennálé, Art Basel/Frieze vásárok, múzeumi vásárlások, galériás háttér — értékeld; elhunyt klasszikusnál az aukciós rekordokat és a művészettörténeti kánont!)*
    - **Hazai / Regionális státusz (X / 10):** Konkrét indoklással (múzeumok, díjak, vezető galériák).
    - **Nemzetközi / Globális piaci státusz (Y / 10):** Konkrét nemzetközi jelenléttel (biennálék, külföldi gyűjtemények, nemzetközi aukciók).

    ### 4. Árazás, Értéknövekedés & Piaci Pozíció
    - **Klasszikus művésznél:** Korabeli eladási ár (eredeti pénznemben), mai vásárlóerő-egyenérték (PPP), és mai aukciós árszint.
    - **Kortárs művésznél:** Pályakezdő galériás árszint vs. mai elsődleges (galériás) és másodlagos (aukciós) árszint forintban/euróban (PPP nélkül, mivel itt a szakmai karrierív hajtja az árat).

    ### 5. Gyűjtői Érdekesség & Ajánlás
    - Egy konkrét alkotói technikai sajátosság és egy rövid gyűjtői/befektetői összegzés.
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
            resp = requests.post(url, headers=headers, json=payload, timeout=30)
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
