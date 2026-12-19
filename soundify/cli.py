"""Outils d'administration : python -m soundify.cli <commande>

  migrate                     applique les migrations
  stats                       sons par source / licence / statut
  quarantine                  liste la quarantaine
  approve <slug>              publie un son en quarantaine (validation humaine)
  remove <slug> [motif]       retire un son (fichier supprimé, empreintes conservées pour bloquer la remise en ligne)
  reclassify                  ré-applique les règles de quarantaine aux sons publics
  misses [N]                  recherches sans résultat = « sons à recréer »
  verify-loudness [N]         re-mesure N sons publics tirés au hasard
  import <fichier> --title … --author … --license CC0-1.0   import manuel d'un fichier local
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import audio, db, library, licenses


def cmd_stats(conn, a):
    rows = conn.execute("SELECT source, license, status, count(*) AS n FROM sounds GROUP BY 1,2,3 ORDER BY 1,2,3").fetchall()
    for r in rows:
        print(f"{r['source']:18} {r['license']:14} {r['status']:11} {r['n']}")
    tot = conn.execute("SELECT status, count(*) n FROM sounds GROUP BY 1").fetchall()
    print("Total :", {r["status"]: r["n"] for r in tot})
    if a.json:
        print(json.dumps([dict(r) for r in rows]))


def cmd_quarantine(conn, a):
    for r in conn.execute("SELECT slug, source, license, quarantine_reason, source_url FROM sounds WHERE status='quarantine' ORDER BY id"):
        print(f"{r['slug']:40} {r['source']:17} {r['license']:12} {r['quarantine_reason']}  {r['source_url'] or ''}")


def cmd_approve(conn, a):
    r = conn.execute("UPDATE sounds SET status='public', quarantine_reason=NULL WHERE slug=%s AND status='quarantine' RETURNING slug",
                     (a.slug,)).fetchone()
    print("Publié :" if r else "Introuvable en quarantaine :", a.slug)
    return 0 if r else 1


def cmd_remove(conn, a):
    r = conn.execute("UPDATE sounds SET status='removed', quarantine_reason=%s WHERE slug=%s AND status<>'removed' RETURNING slug",
                     (f"retiré : {a.reason}", a.slug)).fetchone()
    if not r:
        print("Introuvable :", a.slug)
        return 1
    library.media_path(a.slug).unlink(missing_ok=True)
    db.log_ingest(conn, "moderation", a.slug, "removed", a.reason)
    print("Retiré :", a.slug)
    return 0


def cmd_reclassify(conn, a):
    for slug, reason in library.reclassify(conn):
        print(f"→ quarantaine : {slug:40} {reason}")


def cmd_misses(conn, a):
    for r in conn.execute("SELECT query, hits, last_at FROM search_misses ORDER BY hits DESC, last_at DESC LIMIT %s", (a.n,)):
        print(f"{r['hits']:5}  {r['query']}")


def cmd_verify(conn, a):
    rows = conn.execute("SELECT slug, loudness_lufs FROM sounds WHERE status='public' ORDER BY random() LIMIT %s", (a.n,)).fetchall()
    worst = 0.0
    for r in rows:
        m = audio.measure_loudness(library.media_path(r["slug"]))
        dev = abs(m["input_i"] - (-14))
        worst = max(worst, dev)
        print(f"{r['slug']:42} {m['input_i']:7.2f} LUFS  TP {m['input_tp']:6.2f} dBTP  écart {dev:.2f}")
    print(f"Écart max : {worst:.2f} LU")
    return 0 if worst <= 1.0 else 2


def cmd_import(conn, a):
    if not licenses.is_accepted(a.license):
        print("Licence refusée :", a.license)
        return 1
    try:
        row = library.add_sound(conn, Path(a.file), title=a.title, author=a.author, license=a.license, source="upload",
                                source_id=f"cli:{time.time_ns()}", description=a.description,
                                tags=a.tags.split(",") if a.tags else [], source_label="import administrateur",
                                license_proof={"declared_by": "admin-cli", "license": a.license, "author": a.author})
    except audio.AudioRejected as e:
        print("Refusé :", e.message)
        return 1
    print(row["status"], row["slug"], row.get("quarantine_reason") or "")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="soundify.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate")
    s = sub.add_parser("stats"); s.add_argument("--json", action="store_true")
    sub.add_parser("quarantine")
    sub.add_parser("reclassify")
    s = sub.add_parser("approve"); s.add_argument("slug")
    s = sub.add_parser("remove"); s.add_argument("slug"); s.add_argument("reason", nargs="?", default="demande de retrait")
    s = sub.add_parser("misses"); s.add_argument("n", nargs="?", type=int, default=50)
    s = sub.add_parser("verify-loudness"); s.add_argument("n", nargs="?", type=int, default=10)
    s = sub.add_parser("import"); s.add_argument("file"); s.add_argument("--title", required=True)
    s.add_argument("--author", required=True); s.add_argument("--license", default="CC0-1.0")
    s.add_argument("--description", default=""); s.add_argument("--tags", default="")
    a = ap.parse_args(argv)
    if a.cmd == "migrate":
        print("Migrations appliquées :", db.migrate() or "aucune")
        return 0
    with db.connect() as conn:
        fn = {"stats": cmd_stats, "quarantine": cmd_quarantine, "approve": cmd_approve, "remove": cmd_remove,
              "misses": cmd_misses, "reclassify": cmd_reclassify, "verify-loudness": cmd_verify, "import": cmd_import}[a.cmd]
        return fn(conn, a) or 0


if __name__ == "__main__":
    sys.exit(main())
