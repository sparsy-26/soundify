"""Connecteurs d'ingestion (liste blanche). Chacun produit des `Candidate` avec leur preuve de licence brute.

Liste noire (jamais d'ingestion automatique, voir INGESTION_SOURCES.md) : Pixabay, BBC Sound Effects, Mixkit,
Zapsplat, Myinstants, Blerp, extraits YouTube/TikTok, sons de marque.
"""
from __future__ import annotations

import html
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator
from urllib.parse import quote

import httpx

from .. import licenses
from ..config import settings
from . import synth

BLACKLIST_HOSTS = ("pixabay.com", "bbcrewind.co.uk", "sound-effects.bbcrewind", "mixkit.co", "zapsplat.com",
                   "myinstants.com", "blerp.com", "youtube.com", "youtu.be", "tiktok.com")


@dataclass
class Candidate:
    source: str
    source_id: str
    title: str
    author: str
    license: str
    license_proof: dict
    description: str = ""
    tags: list[str] = field(default_factory=list)
    author_url: str | None = None
    source_url: str | None = None
    download_url: str | None = None
    local_path: Path | None = None         # pour les sons générés localement
    source_label: str = ""
    force_quarantine: str | None = None


def strip_html(s: str | None) -> str:
    if not s:
        return ""
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def client() -> httpx.Client:
    return httpx.Client(headers={"User-Agent": settings.user_agent}, timeout=30, follow_redirects=True)


# ---------------------------------------------------------------- 1. Soundify Originals (CC0, générés)
def originals(workdir: Path, commit: str = "") -> Iterator[Candidate]:
    workdir.mkdir(parents=True, exist_ok=True)
    for spec in synth.SPECS:
        for v in range(spec.variants):
            path = workdir / f"{spec.key}-{v}.wav"
            synth.write_wav(synth.render(spec, v), path)
            suffix = f" #{v + 1}" if spec.variants > 1 else ""
            yield Candidate(
                source="originals", source_id=f"{synth.GENERATOR_VERSION}:{spec.key}:{v}",
                title=f"{spec.title_fr}{suffix}", author="Soundify Originals", license="CC0-1.0",
                description=f"{spec.description} ({spec.title_en}, son synthétisé par Soundify.)",
                tags=spec.tags + ["soundify originals", "cc0"], local_path=path,
                source_label="Soundify Originals (synthèse procédurale)",
                license_proof={
                    "type": "original_procedural", "license": "CC0-1.0",
                    "statement": "Son entièrement synthétisé par le code de Soundify (oscillateurs, bruit, enveloppes), "
                                 "sans échantillon externe ; dédié au domaine public par le projet (CC0 1.0).",
                    "generator": f"soundify.ingest.synth.{spec.gen.__name__}",
                    "generator_version": synth.GENERATOR_VERSION, "variant": v,
                    "seed": synth.seed_for(spec.key, v), "code_commit": commit,
                })


# ---------------------------------------------------------------- 2. Wikimedia Commons
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
COMMONS_CATEGORIES = [
    "Category:Audio files of sound effects",
    "Category:Sound effects",
    "Category:Audio files of applause",
    "Category:Audio files of laughter",
    "Category:Audio files of bells",
    "Category:Audio files of whistles",
    "Category:Audio files of horns",
    "Category:Audio files of explosions",
    "Category:Audio files of NASA",
]
COMMONS_SEARCHES = [
    "sound effect", "applause", "laugh", "horn", "beep", "whistle", "bell ring", "explosion", "buzzer",
    "drum roll", "cymbal", "fanfare", "alarm", "siren", "countdown", "Apollo", "liftoff", "cat meow", "dog bark",
    "duck quack", "rooster", "thunder", "door slam", "glass break", "pop", "click", "gong", "cash register",
    "camera shutter", "typewriter", "telephone ring", "kazoo", "whoosh", "scream", "yawn", "burp", "snore",
]
COMMONS_EM = "LicenseShortName|LicenseUrl|Artist|ImageDescription|Copyrighted|UsageTerms|AttributionRequired|Credit|ObjectName|Categories"
AUDIO_MIMES = ("audio/", "application/ogg")
COMMONS_MAX_BYTES = 4 * 1024 * 1024


def _commons_candidate(page: dict) -> Candidate | None:
    ii = (page.get("imageinfo") or [{}])[0]
    mime, size = ii.get("mime", ""), int(ii.get("size") or 0)
    if not mime.startswith(AUDIO_MIMES) or not ii.get("url") or size == 0 or size > COMMONS_MAX_BYTES:
        return None
    em = {k: (v or {}).get("value") for k, v in (ii.get("extmetadata") or {}).items()}
    code = licenses.from_url(em.get("LicenseUrl")) or licenses.from_wikimedia_short_name(em.get("LicenseShortName"))
    if not licenses.is_accepted(code):
        return None
    cats = (em.get("Categories") or "").lower()
    if code == "PD" and "pd-usgov-nasa" in cats:
        code = "PD-NASA"
    force_q = None
    if code in ("PD", "PD-NASA"):
        # « Domaine public » générique sur Commons = auto-déclaration souvent erronée (ex. logos sonores de marque)
        force_q = "Wikimedia : domaine public générique, vérification humaine requise"
    title = page["title"].removeprefix("File:")
    if title.startswith("LL-Q"):
        return None   # prononciations Lingua Libre : hors périmètre (pas des effets sonores)
    title_clean = re.sub(r"\.(ogg|oga|wav|mp3|flac|opus|webm)$", "", title, flags=re.I).replace("_", " ").strip()
    artist_html = em.get("Artist") or ""
    m = re.search(r'href="([^"]+)"', artist_html)
    author_url = m.group(1) if m else None
    if author_url and author_url.startswith("//"):
        author_url = "https:" + author_url
    author = strip_html(artist_html) or strip_html(em.get("Credit")) or "Auteur inconnu (Wikimedia Commons)"
    desc = strip_html(em.get("ImageDescription"))[:600]
    tags = [w for w in re.findall(r"[a-zà-ÿ]{3,}", title_clean.lower())][:6] + ["wikimedia commons"]
    # « Domaine public » générique : sur Commons il recouvre aussi PD-textlogo, PD-ineligible, marques…
    # → jamais publié automatiquement (incident « Taco Bell Bong », voir OPS_LOG / ADR-006).
    quarantine = None
    if code == "PD":
        quarantine = "Commons : domaine public générique, modèle à vérifier (marque, logo sonore, PD-ineligible…)"
    return Candidate(
        force_quarantine=quarantine,
        source="wikimedia", source_id=str(page["pageid"]), title=title_clean[:140], author=author[:200],
        author_url=author_url, license=code, description=desc or f"Fichier audio « {title_clean} » de Wikimedia Commons.",
        tags=tags, source_url=ii.get("descriptionurl"), download_url=ii["url"],
        source_label="Wikimedia Commons", force_quarantine=force_q,
        license_proof={"type": "wikimedia_extmetadata", "api": COMMONS_API, "title": page["title"],
                       "pageid": page["pageid"], "descriptionurl": ii.get("descriptionurl"),
                       "mime": mime, "size": size, "extmetadata": em,
                       "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})


def _commons_pages(c: httpx.Client, params: dict, max_pages: int) -> Iterator[dict]:
    base = {"action": "query", "format": "json", "formatversion": "2", "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata", "iiextmetadatafilter": COMMONS_EM, "maxlag": "5"}
    cont: dict = {}
    for _ in range(max_pages):
        r = c.get(COMMONS_API, params={**base, **params, **cont})
        r.raise_for_status()
        d = r.json()
        for p in (d.get("query") or {}).get("pages", []):
            yield p
        if "continue" not in d:
            return
        cont = d["continue"]
        time.sleep(0.5)    # politesse envers l'API


def wikimedia(max_pages_per_query: int = 3) -> Iterator[Candidate]:
    seen: set[int] = set()
    with client() as c:
        queue = list(COMMONS_CATEGORIES)
        visited_cats: set[str] = set()
        depth = {cat: 0 for cat in queue}
        while queue:
            cat = queue.pop(0)
            if cat in visited_cats:
                continue
            visited_cats.add(cat)
            # sous-catégories (profondeur 1)
            if depth[cat] < 1:
                r = c.get(COMMONS_API, params={"action": "query", "list": "categorymembers", "cmtitle": cat,
                                               "cmtype": "subcat", "cmlimit": "50", "format": "json"})
                for m in r.json().get("query", {}).get("categorymembers", []):
                    if m["title"] not in depth:
                        depth[m["title"]] = depth[cat] + 1
                        queue.append(m["title"])
            for p in _commons_pages(c, {"generator": "categorymembers", "gcmtitle": cat, "gcmtype": "file",
                                        "gcmlimit": "50"}, max_pages_per_query):
                if p.get("pageid") in seen:
                    continue
                seen.add(p.get("pageid"))
                cand = _commons_candidate(p)
                if cand:
                    yield cand
        for q in COMMONS_SEARCHES:
            for p in _commons_pages(c, {"generator": "search", "gsrsearch": f"filetype:audio {q}", "gsrnamespace": "6",
                                        "gsrlimit": "50"}, max_pages_per_query):
                if p.get("pageid") in seen:
                    continue
                seen.add(p.get("pageid"))
                cand = _commons_candidate(p)
                if cand:
                    yield cand


# ---------------------------------------------------------------- 3. NASA (images-api.nasa.gov, sans clé)
NASA_API = "https://images-api.nasa.gov"
NASA_MAX_BYTES = 600 * 1024        # ≈ 30 s en MP3 128 kbit/s : au-delà, inutile de télécharger
THIRD_PARTY = re.compile(r"copyright|courtesy of|©|all rights reserved|used with permission", re.I)


def nasa(max_pages: int = 5) -> Iterator[Candidate]:
    with client() as c:
        for page in range(1, max_pages + 1):
            r = c.get(f"{NASA_API}/search", params={"media_type": "audio", "page": page, "page_size": 100})
            if r.status_code != 200:
                return
            items = r.json()["collection"]["items"]
            if not items:
                return
            for it in items:
                data = it["data"][0]
                text = " ".join(str(data.get(k, "")) for k in ("description", "title", "secondary_creator", "photographer"))
                if THIRD_PARTY.search(text):
                    continue          # matériel appartenant à un tiers : exclu
                assets = c.get(f"{NASA_API}/asset/{quote(data['nasa_id'])}").json()["collection"]["items"]
                mp3 = next((a["href"] for a in assets if a["href"].endswith("~128k.mp3")), None) \
                    or next((a["href"] for a in assets if a["href"].endswith(".mp3")), None)
                if not mp3:
                    continue
                mp3 = mp3.replace("http://", "https://").replace(" ", "%20")
                h = c.head(mp3)
                size = int(h.headers.get("content-length") or 0)
                if not size or size > NASA_MAX_BYTES:
                    continue
                yield Candidate(
                    source="nasa", source_id=data["nasa_id"], title=data.get("title", data["nasa_id"])[:140],
                    author=f"NASA ({data.get('center', '')})".replace(" ()", ""), license="PD-NASA",
                    description=strip_html(data.get("description"))[:600], tags=(data.get("keywords") or [])[:6] + ["nasa"],
                    source_url=f"https://images.nasa.gov/details/{data['nasa_id']}", download_url=mp3,
                    source_label="NASA Image and Video Library",
                    license_proof={"type": "nasa_media_usage", "item": data,
                                   "policy": "https://www.nasa.gov/nasa-brand-center/images-and-media/",
                                   "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})


# ---------------------------------------------------------------- 4. Internet Archive (toujours en quarantaine)
IA_SEARCH = "https://archive.org/advancedsearch.php"
IA_QUERY = ('mediatype:audio AND (subject:"sound effect" OR subject:"sound effects" OR subject:sfx) AND '
            '(licenseurl:*publicdomain/zero* OR licenseurl:*publicdomain/mark* OR licenseurl:*licenses/by/*)')


def internet_archive(max_items: int = 30) -> Iterator[Candidate]:
    with client() as c:
        r = c.get(IA_SEARCH, params={"q": IA_QUERY, "fl[]": ["identifier", "licenseurl", "title", "creator"],
                                     "rows": max_items, "output": "json", "sort[]": "downloads desc"})
        for doc in r.json().get("response", {}).get("docs", []):
            ident = doc["identifier"]
            code = licenses.from_url(doc.get("licenseurl"))
            if not licenses.is_accepted(code):
                continue
            meta = c.get(f"https://archive.org/metadata/{ident}").json()
            files = [f for f in meta.get("files", []) if f.get("name", "").lower().endswith((".mp3", ".ogg", ".wav", ".flac"))
                     and f.get("source") == "original" and 0 < float(f.get("length") or 99) <= settings.max_duration_s
                     and int(f.get("size") or 0) <= settings.max_bytes]
            for f in files[:2]:
                creator = doc.get("creator") or meta.get("metadata", {}).get("creator") or "Inconnu (Internet Archive)"
                if isinstance(creator, list):
                    creator = ", ".join(creator)
                yield Candidate(
                    source="internet_archive", source_id=f"{ident}/{f['name']}",
                    title=(f.get("title") or Path(f["name"]).stem)[:140], author=str(creator)[:200], license=code,
                    description=strip_html(str(meta.get("metadata", {}).get("description", "")))[:600],
                    tags=["internet archive"], source_url=f"https://archive.org/details/{ident}",
                    download_url=f"https://archive.org/download/{ident}/{quote(f['name'])}",
                    source_label="Internet Archive",
                    force_quarantine="Internet Archive : licence déclarée par le déposant, vérification humaine requise",
                    license_proof={"type": "internet_archive_metadata", "identifier": ident, "file": f,
                                   "licenseurl": doc.get("licenseurl"), "metadata": meta.get("metadata", {}),
                                   "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})


SOURCES = {"originals": originals, "wikimedia": wikimedia, "nasa": nasa, "internet_archive": internet_archive}
