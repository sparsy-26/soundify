"""python -m soundify.ingest [--source originals,wikimedia,nasa,internet_archive] [--limit N] [--loop HEURES]"""
import argparse
import time

from .. import db
from .runner import run
from .sources import SOURCES


def main():
    ap = argparse.ArgumentParser(prog="soundify.ingest")
    ap.add_argument("--source", default="originals,wikimedia,nasa,internet_archive")
    ap.add_argument("--limit", type=int, default=None, help="sons acceptés max par source")
    ap.add_argument("--loop", type=float, default=0, help="relancer toutes les N heures (worker planifié)")
    a = ap.parse_args()
    names = [s.strip() for s in a.source.split(",") if s.strip()]
    unknown = [n for n in names if n not in SOURCES]
    if unknown:
        ap.error(f"source inconnue : {unknown}")
    db.migrate()
    while True:
        stats = run(names, a.limit)
        print("Bilan :", dict(stats), flush=True)
        if not a.loop:
            break
        time.sleep(a.loop * 3600)


if __name__ == "__main__":
    main()
