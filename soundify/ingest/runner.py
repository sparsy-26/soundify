"""Worker d'ingestion : télécharge, valide, traite et range chaque candidat (public ou quarantaine)."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import time
from collections import Counter
from pathlib import Path

import httpx

from .. import audio, db, library
from ..config import settings
from .sources import BLACKLIST_HOSTS, SOURCES, Candidate, client


def _commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                              cwd=Path(__file__).resolve().parents[2]).stdout.strip()
    except OSError:
        return ""


DOWNLOAD_DELAY_S = 1.5      # politesse : au plus ~1 téléchargement toutes les 1,5 s
_last_download = [0.0]


def download(c, url: str, dest: Path, retries: int = 4) -> None:
    host = url.split("/")[2].lower()
    if any(b in host for b in BLACKLIST_HOSTS):
        raise audio.AudioRejected("blacklist", f"Hôte en liste noire : {host}")
    for attempt in range(retries):
        wait = DOWNLOAD_DELAY_S - (time.monotonic() - _last_download[0])
        if wait > 0:
            time.sleep(wait)
        _last_download[0] = time.monotonic()
        try:
            _download_once(c, url, dest)
            return
        except httpx.HTTPStatusError as e:
            if e.response.status_code not in (429, 503) or attempt == retries - 1:
                raise
            # Respect de Retry-After (en secondes), sinon recul exponentiel
            ra = e.response.headers.get("retry-after", "")
            time.sleep(min(120, float(ra)) if ra.isdigit() else 10 * 2 ** attempt)


def _download_once(c, url: str, dest: Path) -> None:
    size = 0
    with c.stream("GET", url) as r:
        r.raise_for_status()
        with dest.open("wb") as f:
            for chunk in r.iter_bytes(1 << 16):
                size += len(chunk)
                if size > settings.max_bytes:
                    raise audio.AudioRejected("too_large", "Fichier source trop lourd.")
                f.write(chunk)


def ingest_one(conn, c, cand: Candidate, tmp: Path) -> tuple[str, str | None]:
    if conn.execute("SELECT 1 FROM sounds WHERE source=%s AND source_id=%s", (cand.source, cand.source_id)).fetchone():
        return "skipped", "déjà présent"
    src = cand.local_path
    if src is None:
        src = tmp / "download.bin"
        download(c, cand.download_url, src)
    row = library.add_sound(
        conn, src, title=cand.title, author=cand.author, license=cand.license, source=cand.source,
        source_id=cand.source_id, license_proof=cand.license_proof, description=cand.description,
        tags=cand.tags, author_url=cand.author_url, source_url=cand.source_url, source_label=cand.source_label,
        force_quarantine=cand.force_quarantine)
    return row["status"], row.get("quarantine_reason")


def run(sources: list[str], limit: int | None = None, verbose: bool = True) -> Counter:
    stats: Counter = Counter()
    tmp_root = Path(tempfile.mkdtemp(prefix="sfy-ingest-"))
    try:
        with client() as c:
            for name in sources:
                gen = SOURCES[name]
                it = gen(tmp_root / "originals", _commit()) if name == "originals" else gen()
                accepted = 0
                for cand in it:
                    if limit and accepted >= limit:
                        break
                    work = tmp_root / "w"
                    work.mkdir(exist_ok=True)
                    try:
                        with db.connect() as conn:
                            outcome, reason = ingest_one(conn, c, cand, work)
                            db.log_ingest(conn, cand.source, cand.source_id, outcome, reason)
                    except (audio.AudioRejected, library.DuplicateSound) as e:
                        outcome, reason = ("skipped" if isinstance(e, library.DuplicateSound) else "rejected"), str(e)
                        with db.connect() as conn:
                            db.log_ingest(conn, cand.source, cand.source_id, outcome, reason)
                    except Exception as e:   # erreur réseau, etc. : on journalise et on continue
                        outcome, reason = "error", f"{type(e).__name__}: {e}"[:300]
                        with db.connect() as conn:
                            db.log_ingest(conn, cand.source, cand.source_id, "rejected", reason)
                    finally:
                        shutil.rmtree(work, ignore_errors=True)
                    stats[(name, outcome)] += 1
                    if outcome in ("public", "quarantine"):
                        accepted += 1
                    if verbose:
                        print(f"[{name}] {outcome:10} {cand.title[:60]!r} {reason or ''}", flush=True)
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)
    return stats
