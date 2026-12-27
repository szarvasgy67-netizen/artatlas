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
    - "value_huf": pontosan 5 darab egész szám (a művész legtöbbet forgó, tipikus munkáinak MEDIÁN / JELLEMZŐ piaci ára forintban, NEM a ritka aukciós rekord!):
      * Hazai feltörekvő kortárs: 150 000 – 450 000 Ft
      * Hazai elismert középnemzedéki kortárs (pl. Soós Nóra, Cseke Szilárd, Haász Katalin): pályakezdéskor 150 000 – 300 000 Ft, napjainkban tipikusan 500 000 – 1 600 000 Ft.
      * Hazai neoavantgárd / kortárs csúcs (pl. Bak Imre, Maurer Dóra, Nádler István): bár vannak 15–30M Ft-os főműveik, a piacon forgó tipikus műveik többsége 2 500 000 – 9 500 000 Ft között mozog.
      * Klasszikus magyar „blue-chip” mester (pl. Berény Róbert, Rippl-Rónai): tipikusan 25 000 000 – 180 000 000 Ft.
      * Nemzetközi szupersztár (pl. Klimt, Picasso): tipikusan 500 000 000 – 10 000 000 000 Ft.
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
