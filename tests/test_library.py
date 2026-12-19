import numpy as np
import pytest

from soundify import audio, cli, library, licenses
from soundify.ingest import synth


def test_license_whitelist():
    assert licenses.from_url("https://creativecommons.org/publicdomain/zero/1.0/") == "CC0-1.0"
    assert licenses.from_url("http://creativecommons.org/licenses/by-sa/4.0/") == "CC-BY-SA-4.0"
    assert licenses.from_url("https://creativecommons.org/licenses/by-nc/4.0/") is None     # NC refusé
    assert licenses.from_url("https://creativecommons.org/licenses/by-nd/4.0/") is None     # ND refusé
    assert licenses.from_wikimedia_short_name("CC BY-SA 3.0") == "CC-BY-SA-3.0"
    assert licenses.from_wikimedia_short_name("CC0") == "CC0-1.0"
    assert licenses.from_wikimedia_short_name("Fair use") is None


def test_unknown_license_is_rejected(add):
    with pytest.raises(audio.AudioRejected):
        add(license="CC-BY-NC-4.0")


def test_proof_is_required(conn, fixtures_dir):
    with pytest.raises(audio.AudioRejected):
        library.add_sound(conn, fixtures_dir / "tone.wav", title="x", author="y", license="CC0-1.0",
                          source="test", source_id="np", license_proof={})


def test_every_public_sound_has_license_and_proof(add, conn):
    add(); add(title="Autre", file="tone.ogg")
    bad = conn.execute("SELECT count(*) n FROM sounds WHERE status='public' AND (license='' OR license_proof='{}'::jsonb OR author='')").fetchone()
    assert bad["n"] == 0


def test_takedown_end_to_end_blocks_reupload(add, conn):
    s = add(title="Son à retirer")
    assert library.media_path(s["slug"]).exists()
    assert cli.main(["remove", s["slug"], "test de retrait"]) == 0
    assert not library.media_path(s["slug"]).exists()
    assert library.get_public(conn, s["slug"]) is None
    again = add(title="Remise en ligne", source_id="reupload")      # même fichier
    assert again["status"] == "quarantine" and "retiré" in again["quarantine_reason"]


def test_duplicate_is_refused(add):
    add(title="Original")
    with pytest.raises(library.DuplicateSound):
        add(title="Copie")


def test_slugs_are_unique_and_clean(add):
    a = add(title="Écho ÉNORME !!")
    b = add(title="Écho ÉNORME !!", file="tone.ogg")
    assert a["slug"] == "echo-enorme" and b["slug"].startswith("echo-enorme-") and a["slug"] != b["slug"]


def test_risk_words():
    assert library.risk_reason("Mario coin", "", [])
    assert library.risk_reason("Pièce 8-bit", "", ["coin"]) is None


def test_synth_is_deterministic_and_short():
    for spec in synth.SPECS:
        a, b = synth.render(spec, 0), synth.render(spec, 0)
        assert np.array_equal(a, b)
        assert 0 < a.size / synth.SR <= 30
