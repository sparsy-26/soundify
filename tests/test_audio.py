import pytest

from soundify import audio


@pytest.mark.parametrize("name,kind", [("tone.wav", "wav"), ("tone.mp3", "mp3"), ("tone.ogg", "ogg"), ("tone.flac", "flac")])
def test_accepts_the_four_formats(fixtures_dir, name, kind):
    info = audio.validate(fixtures_dir / name)
    assert info["type"] == kind
    assert 1.9 < info["duration_s"] < 2.2


@pytest.mark.parametrize("name,code", [
    ("fake.mp3", "bad_type"),          # l'extension ment : texte brut
    ("lying.wav", "type_mismatch"),    # en-tête WAV mais contenu illisible / incohérent
    ("huge.wav", "too_large"),
    ("too_long.wav", "too_long"),
    ("video.ogg", "bad_streams"),
])
def test_rejects_invalid_files(fixtures_dir, name, code):
    with pytest.raises(audio.AudioRejected) as e:
        audio.validate(fixtures_dir / name)
    assert e.value.code in (code, "unreadable")


def test_rejects_silence(fixtures_dir):
    with pytest.raises(audio.AudioRejected) as e:
        audio.process(fixtures_dir / "silent.wav")
    assert e.value.code == "silent"


@pytest.mark.parametrize("name", ["quiet_padded.wav", "loud_long.mp3", "tone.ogg", "tone.flac"])
def test_normalizes_to_minus_14_lufs(fixtures_dir, name):
    p = audio.process(fixtures_dir / name)
    assert abs(p.loudness_lufs - (-14)) <= 1.0, p.loudness_lufs
    assert p.true_peak_db <= -0.5
    assert len(p.peaks) == audio.PEAK_BUCKETS and max(p.peaks) == 1.0
    assert audio.sniff_type(p.mp3_path.read_bytes()[:16]) == "mp3"
    assert p.sha256_original != p.sha256_normalized    # le fichier importé n'est jamais servi tel quel


def test_trims_leading_and_trailing_silence(fixtures_dir):
    p = audio.process(fixtures_dir / "quiet_padded.wav")   # 1 s + 1,5 s + 1 s
    assert 1300 <= p.duration_ms <= 1800, p.duration_ms


def test_sniff_type():
    assert audio.sniff_type(b"RIFF\0\0\0\0WAVEfmt ") == "wav"
    assert audio.sniff_type(b"OggS\0\2") == "ogg"
    assert audio.sniff_type(b"fLaC\0\0") == "flac"
    assert audio.sniff_type(b"ID3\3\0") == "mp3"
    assert audio.sniff_type(b"\xff\xfb\x90\x00") == "mp3"
    assert audio.sniff_type(b"<html>") is None
    assert audio.sniff_type(b"\x89PNG\r\n") is None
