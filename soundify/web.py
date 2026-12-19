"""Application web Soundify (FastAPI + Jinja2, sans JavaScript tiers)."""
from __future__ import annotations

import hmac
import re
import secrets
import shutil
import tempfile
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import __version__, audio, db, library, licenses
from .config import settings

HERE = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(HERE / "templates"))
templates.env.globals.update(license_label=licenses.label, version=__version__, source_url=settings.source_url,
                             base="", static_mode=False, sound_path=lambda slug: f"/s/{slug}",
                             mp3_path=lambda slug: f"/s/{slug}.mp3")
templates.env.filters["safe_url"] = lambda u: u if isinstance(u, str) and re.match(r"^https?://", u) else None
templates.env.filters["duration"] = lambda ms: f"{(ms or 0) / 1000:.1f} s"

app = FastAPI(title="Soundify", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=str(HERE / "static")), name="static")

CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; media-src 'self'; "
       "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


# ---------------------------------------------------------------- limitation de débit (mémoire, par IP)
class RateLimiter:
    def __init__(self):
        self.hits: dict[tuple[str, str], deque] = defaultdict(deque)

    def allow(self, key: str, bucket: str, limit: int, window_s: int) -> bool:
        now = time.monotonic()
        q = self.hits[(bucket, key)]
        while q and q[0] <= now - window_s:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True

    def reset(self):
        self.hits.clear()


limiter = RateLimiter()


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response: Response = await call_next(request)
    response.headers.setdefault("Content-Security-Policy", CSP)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    origin = request.headers.get("origin")
    if request.url.path.startswith("/api/") and origin and origin in settings.cors_origins:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"
    return response


def public_json(s: dict) -> dict:
    return {
        "slug": s["slug"], "title": s["title"], "description": s["description"], "tags": s["tags"],
        "duration_ms": s["duration_ms"], "license": s["license"], "license_label": licenses.label(s["license"]),
        "license_url": s["license_url"], "author": s["author"], "author_url": s["author_url"],
        "attribution": s["attribution"], "source": s["source"], "source_url": s["source_url"],
        "page_url": f"{settings.base_url}/s/{s['slug']}", "mp3_url": f"{settings.base_url}/s/{s['slug']}.mp3",
    }


# ---------------------------------------------------------------- pages
@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return FileResponse(HERE / "static" / "favicon.svg", media_type="image/svg+xml")


@app.get("/healthz")
def healthz():
    with db.connect() as conn:
        conn.execute("SELECT 1")
    return {"ok": True, "version": __version__}


@app.get("/", response_class=HTMLResponse)
def home(request: Request, q: str = ""):
    if q and not limiter.allow(client_ip(request), "search", settings.search_rate_per_min, 60):
        return templates.TemplateResponse(request, "error.html", {"message": "Trop de recherches, réessayez dans une minute."}, status_code=429)
    with db.connect() as conn:
        sounds = library.search(conn, q[:100], limit=48)
        total = conn.execute("SELECT count(*) AS n FROM sounds WHERE status='public'").fetchone()["n"]
    return templates.TemplateResponse(request, "index.html", {"sounds": sounds, "q": q, "total": total})


@app.get("/api/search")
def api_search(request: Request, q: str = "", limit: int = 20, offset: int = 0):
    if not limiter.allow(client_ip(request), "search", settings.search_rate_per_min, 60):
        return JSONResponse({"error": "rate_limited"}, status_code=429)
    with db.connect() as conn:
        rows = library.search(conn, q[:100], limit=max(1, min(limit, 50)), offset=max(0, offset))
    return {"query": q, "results": [public_json(r) for r in rows]}


@app.api_route("/s/{slug}.mp3", methods=["GET", "HEAD"])
def sound_file(slug: str):
    with db.connect() as conn:
        s = library.get_public(conn, slug)
    path = library.media_path(slug)
    if not s or not path.exists():
        return Response("Son introuvable", status_code=404, media_type="text/plain")
    return FileResponse(path, media_type="audio/mpeg", headers={
        "Cache-Control": "public, max-age=86400", "Content-Disposition": f'inline; filename="{slug}.mp3"'})


@app.get("/s/{slug}", response_class=HTMLResponse)
def sound_page(request: Request, slug: str):
    with db.connect() as conn:
        s = library.get_public(conn, slug)
    if not s:
        return templates.TemplateResponse(request, "error.html", {"message": "Ce son n'existe pas ou a été retiré."}, status_code=404)
    return templates.TemplateResponse(request, "sound.html", {"s": s, "page_url": f"{settings.base_url}/s/{slug}"})


@app.get("/api/sounds/{slug}")
def api_sound(slug: str):
    with db.connect() as conn:
        s = library.get_public(conn, slug)
    if not s:
        return JSONResponse({"error": "not_found"}, status_code=404)
    return public_json(s)


# ---------------------------------------------------------------- import manuel (administrateur uniquement)
UPLOAD_LICENSES = ["CC0-1.0", "CC-BY-4.0", "CC-BY-SA-4.0"]


@app.get("/admin/import", response_class=HTMLResponse)
def upload_form(request: Request):
    if not settings.admin_token:
        return templates.TemplateResponse(request, "error.html", {"message": "Import désactivé sur cette instance."}, status_code=404)
    token = secrets.token_urlsafe(24)
    resp = templates.TemplateResponse(request, "upload.html", {"csrf": token, "licenses": UPLOAD_LICENSES})
    resp.set_cookie("sfy_csrf", token, httponly=True, samesite="strict", secure=settings.base_url.startswith("https"))
    return resp


@app.post("/admin/import")
async def upload(request: Request, file: UploadFile = File(...), title: str = Form(...), author: str = Form(...),
                 license: str = Form(...), description: str = Form(""), tags: str = Form(""),
                 admin_token: str = Form(...), csrf: str = Form(...)):
    def fail(msg, code=400):
        return templates.TemplateResponse(request, "error.html", {"message": msg}, status_code=code)

    if not settings.admin_token:
        return fail("Import désactivé sur cette instance.", 404)
    cookie = request.cookies.get("sfy_csrf", "")
    if not cookie or not hmac.compare_digest(cookie, csrf):
        return fail("Jeton de sécurité invalide, rechargez la page.", 403)
    if not hmac.compare_digest(admin_token, settings.admin_token):
        return fail("Jeton administrateur incorrect.", 403)
    if not limiter.allow(client_ip(request), "upload", settings.upload_rate_per_hour, 3600):
        return fail("Trop d'imports, réessayez plus tard.", 429)
    if license not in UPLOAD_LICENSES:
        return fail("Licence non acceptée.")
    tmpdir = Path(tempfile.mkdtemp(prefix="sfy-up-"))
    src = tmpdir / "upload.bin"
    try:
        size = 0
        with src.open("wb") as out:
            while chunk := await file.read(1 << 16):
                size += len(chunk)
                if size > settings.max_bytes:
                    return fail(f"Fichier trop lourd (maximum {settings.max_bytes / 1e6:.0f} Mo).", 413)
                out.write(chunk)
        with db.connect() as conn:
            row = library.add_sound(
                conn, src, title=title, author=author, license=license, source="upload",
                source_id=secrets.token_hex(8), description=description,
                tags=[t for t in tags.replace(";", ",").split(",")], source_label="import administrateur",
                license_proof={"declared_by": "admin", "license": license, "author": author,
                               "declared_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
    except audio.AudioRejected as e:
        return fail(e.message, 422)
    except library.DuplicateSound:
        return fail("Ce son existe déjà.", 409)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    if row["status"] != "public":
        return templates.TemplateResponse(request, "error.html", {"message": f"Son importé mais placé en quarantaine : {row['quarantine_reason']}."}, status_code=202)
    return Response(status_code=303, headers={"Location": f"/s/{row['slug']}"})


@app.exception_handler(404)
async def not_found(request: Request, exc):
    return templates.TemplateResponse(request, "error.html", {"message": "Page introuvable."}, status_code=404)
