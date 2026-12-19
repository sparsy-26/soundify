"""Ajout d'un son à la bibliothèque : traitement, stockage, quarantaine, insertion."""
from __future__ import annotations

import re
import secrets
import shutil
import tempfile
import unicodedata
from pathlib import Path

from . import audio, db, licenses
from .config import settings

# Mots qui signalent un risque de contenu protégé (marques, franchises, médias commerciaux) → quarantaine
RISK_WORDS = {
    "windows", "microsoft", "xp", "macintosh", "apple", "iphone", "nokia", "skype", "netflix", "hbo",
    "nintendo", "mario", "zelda", "pokemon", "sega", "sonic", "playstation", "xbox", "minecraft", "fortnite",
    "simpsons", "disney", "pixar", "marvel", "star wars", "lucasfilm", "looney", "warner", "tiktok",
    "youtube", "intro", "theme song", "soundtrack", "ost", "movie", "film clip", "trailer", "meme sound",
    "mlg", "vine", "taco bell", "mcdonald", "coca-cola", "pepsi", "intel", "nbc", "20th century fox", "metro-goldwyn",
    "nokia tune", "playstation startup", "gamecube", "netflix tudum", "hbo intro", "jingle bell", "lyrics", "remix", "cover", "official", "jingle", "logo sound", "sonic logo", "startup sound", "brand", "thx", "mgm",
    # marques / logos sonores (ajout après l'incident « Taco Bell Bong »)
    "taco bell", "mcdonald", "mcdonalds", "coca cola", "pepsi", "intel", "nbc", "cbs", "abc news", "fox",
    "20th century", "universal", "paramount", "columbia pictures", "dreamworks", "samsung", "android", "google",
    "amazon", "alexa", "siri", "facebook", "instagram", "whatsapp", "messenger", "discord", "twitch", "snapchat",
    "msn", "aol", "icq", "playstation", "gameboy", "game boy", "atari", "pac-man", "pacman", "tetris", "street fighter",
    "mortal kombat", "metal gear", "halo", "doom", "half-life", "portal", "call of duty", "among us", "roblox",
    "star trek", "doctor who", "tardis", "r2d2", "r2-d2", "artoo", "lightsaber", "darth", "chewbacca", "jurassic",
    "law and order", "x-files", "seinfeld", "friends", "big bang", "jeopardy", "family feud", "wheel of fortune",
    "who wants to be a millionaire", "price is right", "inception", "titanic", "brand", "trademark", "logo",
}


class DuplicateSound(Exception):
    pass


def slugify(text: str, maxlen: int = 48) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return (t[:maxlen].rstrip("-")) or "son"


def unique_slug(conn, title: str) -> str:
    base = slugify(title)
    if not db.slug_exists(conn, base):
        return base
    while True:
        s = f"{base}-{secrets.token_hex(2)}"
        if not db.slug_exists(conn, s):
            return s


def media_path(slug: str) -> Path:
    return settings.media_dir / "sounds" / f"{slug}.mp3"


def risk_reason(title: str, description: str, tags: list[str]) -> str | None:
    hay = " ".join([title, description, " ".join(tags)]).lower()
    for w in RISK_WORDS:
        if re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", hay):
            return f"mot à risque « {w} » (possible contenu protégé)"
    return None


def reclassify(conn) -> list[tuple[str, str]]:
    """Ré-applique les règles de quarantaine actuelles aux sons publics (après un durcissement des règles)."""
    moved = []
    for s in conn.execute("SELECT * FROM sounds WHERE status='public'").fetchall():
        reason = risk_reason(s["title"], s["description"], s["tags"]) or (s["author"] and risk_reason(s["author"], "", []))
        if not reason and s["source"] == "wikimedia" and s["license"] == "PD":
            reason = "Commons : domaine public générique, modèle à vérifier (marque, logo sonore, PD-ineligible…)"
        if reason:
            conn.execute("UPDATE sounds SET status='quarantine', quarantine_reason=%s WHERE id=%s", (reason, s["id"]))
            moved.append((s["slug"], reason))
    return moved


def removed_match(conn, sha_original: str, sha_norm: str, fp: str | None) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sounds WHERE status='removed' AND (sha256_original=%s OR sha256_normalized=%s OR (fingerprint IS NOT NULL AND fingerprint=%s)) LIMIT 1",
        (sha_original, sha_norm, fp)).fetchone()
    return row is not None


def build_attribution(title: str, author: str, lic: str, source_label: str) -> str:
    return f"« {title} » par {author} — {licenses.label(lic)} — via {source_label}"


def add_sound(conn, src: Path, *, title: str, author: str, license: str, source: str, source_id: str,
              license_proof: dict, description: str = "", tags: list[str] | None = None,
              author_url: str | None = None, source_url: str | None = None, source_label: str | None = None,
              license_url: str | None = None, force_quarantine: str | None = None) -> dict:
    """Traite `src` et l'insère. Renvoie la ligne insérée. Lève audio.AudioRejected / DuplicateSound."""
    tags = sorted({t.strip().lower() for t in (tags or []) if t and t.strip()})[:12]
    if not licenses.is_accepted(license):
        raise audio.AudioRejected("license", f"Licence non acceptée : {license!r}")
    if not license_proof:
        raise audio.AudioRejected("no_proof", "Aucune preuve de licence.")
    if conn.execute("SELECT 1 FROM sounds WHERE source=%s AND source_id=%s", (source, source_id)).fetchone():
        raise DuplicateSound(f"{source}:{source_id}")

    work = Path(tempfile.mkdtemp(prefix="sfy-add-"))
    try:
        p = audio.process(src, work)
        if conn.execute("SELECT 1 FROM sounds WHERE sha256_original=%s AND status<>'removed'",
                        (p.sha256_original,)).fetchone():
            raise DuplicateSound(f"sha:{p.sha256_original[:12]}")
        reason = force_quarantine
        if removed_match(conn, p.sha256_original, p.sha256_normalized, p.fingerprint):
            reason = "correspond à un son déjà retiré"
        reason = reason or risk_reason(title, description, tags) or risk_reason(author, "", [])
        slug = unique_slug(conn, title)
        dest = media_path(slug)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(p.mp3_path), dest)
        row = db.insert_sound(conn, {
            "slug": slug, "title": title.strip()[:140], "description": (description or "").strip()[:1000],
            "tags": tags, "duration_ms": p.duration_ms, "license": license,
            "license_url": license_url or licenses.LICENSES[license][1],
            "author": author.strip()[:200] or "Inconnu", "author_url": author_url,
            "attribution": build_attribution(title, author, license, source_label or source),
            "source": source, "source_id": source_id, "source_url": source_url,
            "license_proof": license_proof, "status": "quarantine" if reason else "public",
            "quarantine_reason": reason, "sha256_original": p.sha256_original,
            "sha256_normalized": p.sha256_normalized, "fingerprint": p.fingerprint,
            "loudness_lufs": p.loudness_lufs, "true_peak_db": p.true_peak_db, "peaks": p.peaks,
        })
        return row
    finally:
        shutil.rmtree(work, ignore_errors=True)


def search(conn, q: str, limit: int = 30, offset: int = 0) -> list[dict]:
    words = re.findall(r"[\w]+", unicodedata.normalize("NFKC", q.lower()))[:8]
    if not words:
        return conn.execute(
            "SELECT * FROM sounds WHERE status='public' ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s",
            (limit, offset)).fetchall()
    tsq = " & ".join(f"{w}:*" for w in words)
    rows = conn.execute(
        """SELECT *, ts_rank(search, to_tsquery('simple', %s)) AS rank FROM sounds
           WHERE status='public' AND search @@ to_tsquery('simple', %s)
           ORDER BY rank DESC, id DESC LIMIT %s OFFSET %s""",
        (tsq, tsq, limit, offset)).fetchall()
    if not rows and offset == 0:
        conn.execute(
            """INSERT INTO search_misses (query) VALUES (%s)
               ON CONFLICT (query) DO UPDATE SET hits = search_misses.hits + 1, last_at = now()""",
            (" ".join(words)[:100],))
    return rows


def get_public(conn, slug: str) -> dict | None:
    return conn.execute("SELECT * FROM sounds WHERE slug=%s AND status='public'", (slug,)).fetchone()
