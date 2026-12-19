"""Export de Soundify en site statique (GitHub Pages ou n'importe quel hébergeur de fichiers).

python -m soundify.static_site _site --base-path /soundify --base-url https://user.github.io/soundify

- Seuls les sons au statut « public » sont exportés : la quarantaine n'est jamais publiée.
- La recherche se fait dans le navigateur (filtrage des cartes de l'accueil, index search.json).
- Pas d'import, pas de journal des recherches : ce sont des fonctions serveur (vague 3, Oracle).
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from . import __version__, db, library, licenses
from .config import settings

HERE = Path(__file__).resolve().parent


def make_env(base: str) -> Environment:
    env = Environment(loader=FileSystemLoader(str(HERE / "templates")), autoescape=select_autoescape(["html"]))
    from .web import templates as web_templates   # mêmes filtres que l'application
    env.filters.update(web_templates.env.filters)
    env.globals.update(
        license_label=licenses.label, version=__version__, source_url=settings.source_url, base=base,
        static_mode=True,
        sound_path=lambda slug: f"{base}/s/{slug}/",
        mp3_path=lambda slug: f"{base}/s/{slug}.mp3",
    )
    return env


def search_text(s: dict) -> str:
    return " ".join([s["title"], " ".join(s["tags"]), s["description"], s["author"]]).lower()


def export(out: Path, base_path: str, base_url: str) -> dict:
    base = base_path.rstrip("/")
    base_url = base_url.rstrip("/")
    if out.exists():
        shutil.rmtree(out)
    (out / "s").mkdir(parents=True)
    shutil.copytree(HERE / "static", out / "static")
    (out / ".nojekyll").write_text("")
    env = make_env(base)

    with db.connect() as conn:
        sounds = conn.execute("SELECT * FROM sounds WHERE status='public' ORDER BY created_at DESC, id DESC").fetchall()

    missing = []
    index = []
    sound_tpl = env.get_template("sound.html")
    for s in sounds:
        src = library.media_path(s["slug"])
        if not src.exists():
            missing.append(s["slug"])
            continue
        shutil.copy2(src, out / "s" / f"{s['slug']}.mp3")
        page_dir = out / "s" / s["slug"]
        page_dir.mkdir()
        page_url = f"{base_url}/s/{s['slug']}/"
        (page_dir / "index.html").write_text(sound_tpl.render(s=s, page_url=page_url, q=""), encoding="utf-8")
        index.append({
            "slug": s["slug"], "title": s["title"], "tags": s["tags"], "duration_ms": s["duration_ms"],
            "license": s["license"], "license_label": licenses.label(s["license"]), "license_url": s["license_url"],
            "author": s["author"], "attribution": s["attribution"], "source_url": s["source_url"],
            "page_url": page_url, "mp3_url": f"{base_url}/s/{s['slug']}.mp3",
        })

    published = [s for s in sounds if s["slug"] not in missing]
    (out / "index.html").write_text(env.get_template("index.html").render(
        sounds=published, total=len(published), q="", search_texts={s["slug"]: search_text(s) for s in published}),
        encoding="utf-8")
    (out / "404.html").write_text(env.get_template("error.html").render(message="Ce son n'existe pas ou a été retiré.", q=""),
                                  encoding="utf-8")
    (out / "search.json").write_text(json.dumps({"version": __version__, "sounds": index}, ensure_ascii=False),
                                     encoding="utf-8")
    size = sum(f.stat().st_size for f in out.rglob("*") if f.is_file())
    return {"published": len(published), "missing_files": missing, "bytes": size}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="soundify.static_site")
    ap.add_argument("out", nargs="?", default="_site")
    ap.add_argument("--base-path", default="")
    ap.add_argument("--base-url", default=settings.base_url)
    a = ap.parse_args(argv)
    r = export(Path(a.out), a.base_path, a.base_url)
    print(f"Site statique : {r['published']} sons, {r['bytes'] / 1e6:.1f} Mo, fichiers manquants : {r['missing_files'] or 'aucun'}")
    if r["bytes"] > 950_000_000:
        raise SystemExit("Site trop lourd pour GitHub Pages (limite 1 Go).")


if __name__ == "__main__":
    main()
