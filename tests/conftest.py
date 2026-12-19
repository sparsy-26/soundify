import os
import subprocess
import tempfile
from pathlib import Path

import pytest

os.environ.setdefault("DATABASE_URL", "postgresql://soundify:soundify@localhost:5432/soundify_test")
os.environ["MEDIA_DIR"] = tempfile.mkdtemp(prefix="sfy-test-media-")
os.environ["ADMIN_TOKEN"] = "test-admin-token"
os.environ["BASE_URL"] = "http://testserver"

from soundify import db, library  # noqa: E402


def ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


@pytest.fixture(scope="session")
def fixtures_dir():
    d = Path(tempfile.mkdtemp(prefix="sfy-fx-"))
    tone = ["-f", "lavfi", "-i", "sine=f=440:d=2"]
    ff(*tone, "-af", "volume=-6dB", str(d / "tone.wav"))
    ff(*tone, "-c:a", "libmp3lame", str(d / "tone.mp3"))
    ff(*tone, "-c:a", "libvorbis", str(d / "tone.ogg"))
    ff(*tone, "-c:a", "flac", str(d / "tone.flac"))
    # Son très faible avec silences en tête et en queue
    ff("-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono:d=1", "-f", "lavfi", "-i", "sine=f=660:d=1.5",
       "-filter_complex", "[0][1][0]concat=n=3:v=0:a=1,volume=-20dB", str(d / "quiet_padded.wav"))
    # Son long et fort (8 s, bruit rose)
    ff("-f", "lavfi", "-i", "anoisesrc=color=pink:d=8:a=0.8", str(d / "loud_long.mp3"))
    ff("-f", "lavfi", "-i", "sine=f=300:d=40", str(d / "too_long.wav"))
    ff("-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono:d=2", str(d / "silent.wav"))
    ff("-f", "lavfi", "-i", "testsrc=d=2:s=64x64", "-f", "lavfi", "-i", "sine=d=2", "-shortest", str(d / "video.ogg"))
    (d / "fake.mp3").write_text("ceci n'est pas un son\n" * 50)
    (d / "lying.wav").write_bytes(b"RIFF\x24\x00\x00\x00WAVEjunkjunkjunk" + os.urandom(2000))
    with open(d / "huge.wav", "wb") as f:
        f.write(b"RIFF\xff\xff\xff\xffWAVE")
        f.write(b"\0" * (10 * 1024 * 1024 + 10))
    return d


@pytest.fixture(scope="session", autouse=True)
def database():
    import psycopg
    if not os.environ["DATABASE_URL"].rstrip("/").endswith("_test"):
        pytest.exit("Sécurité : les tests vident la base ; DATABASE_URL doit viser une base *_test.", 2)
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as c:
        c.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
    db.migrate()
    yield


@pytest.fixture
def conn():
    with db.connect() as c:
        c.execute("TRUNCATE sounds, search_misses, ingest_log RESTART IDENTITY")
        c.commit()
        yield c


@pytest.fixture
def add(conn, fixtures_dir):
    counter = {"n": 0}

    def _add(title="Corne de test", tags=("airhorn", "test"), license="CC0-1.0", file="tone.wav", **kw):
        counter["n"] += 1
        row = library.add_sound(conn, fixtures_dir / file, title=title, author=kw.pop("author", "Testeur"),
                                license=license, source=kw.pop("source", "test"),
                                source_id=kw.pop("source_id", f"t{counter['n']}"),
                                license_proof={"test": True}, tags=list(tags), **kw)
        conn.commit()
        return row
    return _add
