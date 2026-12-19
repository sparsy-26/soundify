"""Validation stricte et traitement audio.

Règles (vague 1) :
- type réel vérifié par les en-têtes (magic bytes) ET par ffprobe, jamais par l'extension ;
- 10 Mo max, 30 s max (après rognage des silences en tête et en queue) ;
- on ne sert jamais le fichier importé : tout est décodé, rogné, normalisé à −14 LUFS puis ré-encodé.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .config import settings

SHORT_THRESHOLD_S = 3.0      # en dessous, la mesure intégrée EBU R128 est peu fiable : on mesure sur une boucle
PEAK_BUCKETS = 120
SILENCE_DB = -50


class AudioRejected(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class ProcessedAudio:
    mp3_path: Path
    duration_ms: int
    loudness_lufs: float
    true_peak_db: float
    peaks: list[float]
    fingerprint: str | None
    sha256_original: str
    sha256_normalized: str


# ---------------------------------------------------------------- détection du type réel
def sniff_type(head: bytes) -> str | None:
    """Renvoie 'wav' | 'ogg' | 'flac' | 'mp3' d'après les premiers octets, ou None."""
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "wav"
    if head[:4] == b"OggS":
        return "ogg"
    if head[:4] == b"fLaC":
        return "flac"
    if head[:3] == b"ID3":
        return "mp3"
    if len(head) >= 2 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0 and (head[1] & 0x06) != 0:
        return "mp3"   # synchro de trame MPEG, couche I/II/III
    return None


FFPROBE_FORMATS = {"wav": {"wav"}, "ogg": {"ogg"}, "flac": {"flac"}, "mp3": {"mp3"}}


def _run(cmd: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def probe(path: Path) -> dict:
    r = _run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)])
    if r.returncode != 0:
        raise AudioRejected("unreadable", "Fichier audio illisible ou corrompu.")
    return json.loads(r.stdout or "{}")


def validate(path: Path) -> dict:
    """Valide un fichier importé. Lève AudioRejected sinon. Renvoie {'type', 'duration_s', 'channels'}."""
    size = path.stat().st_size
    if size == 0:
        raise AudioRejected("empty", "Fichier vide.")
    if size > settings.max_bytes:
        raise AudioRejected("too_large", f"Fichier trop lourd ({size / 1e6:.1f} Mo, maximum {settings.max_bytes / 1e6:.0f} Mo).")
    with path.open("rb") as f:
        head = f.read(64)
    kind = sniff_type(head)
    if kind is None:
        raise AudioRejected("bad_type", "Type de fichier non reconnu : seuls MP3, WAV, OGG et FLAC sont acceptés.")
    info = probe(path)
    fmt = (info.get("format") or {}).get("format_name", "")
    if not set(fmt.split(",")) & FFPROBE_FORMATS[kind]:
        raise AudioRejected("type_mismatch", "Le contenu du fichier ne correspond pas à son en-tête.")
    streams = info.get("streams") or []
    audio = [s for s in streams if s.get("codec_type") == "audio"]
    # Tolérés car ignorés au transcodage : pochette (attached_pic) et flux de données (ex. Ogg Skeleton).
    others = [s for s in streams if s.get("codec_type") not in ("audio", "data")
              and not (s.get("disposition") or {}).get("attached_pic")]
    if len(audio) != 1 or others:
        raise AudioRejected("bad_streams", "Le fichier doit contenir exactement une piste audio, sans vidéo.")
    try:
        duration = float((info.get("format") or {}).get("duration") or audio[0].get("duration"))
    except (TypeError, ValueError):
        raise AudioRejected("no_duration", "Durée introuvable.")
    # Tolérance : on autorise un peu plus de 30 s brut car les silences de tête/queue sont rognés ensuite.
    if duration > settings.max_duration_s + 5:
        raise AudioRejected("too_long", f"Son trop long ({duration:.1f} s, maximum {settings.max_duration_s:.0f} s).")
    return {"type": kind, "duration_s": duration, "channels": int(audio[0].get("channels") or 1)}


# ---------------------------------------------------------------- traitement
def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _duration(path: Path) -> float:
    try:
        return float(probe(path)["format"]["duration"])
    except (KeyError, TypeError, ValueError, AudioRejected):
        return 0.0      # flux vide (ex. tout le son était du silence)


def measure_loudness(path: Path) -> dict:
    """Mesure EBU R128 via loudnorm (passe 1). Les sons courts sont mesurés en boucle (≥ 3 s)."""
    dur = _duration(path)
    loops = max(0, math.ceil(SHORT_THRESHOLD_S / max(dur, 0.01)) - 1) if dur < SHORT_THRESHOLD_S else 0
    cmd = ["ffmpeg", "-hide_banner", "-nostats"]
    if loops:
        cmd += ["-stream_loop", str(loops)]
    cmd += ["-i", str(path), "-af",
            f"loudnorm=I={settings.target_lufs}:TP={settings.true_peak_db}:LRA=11:print_format=json",
            "-f", "null", "-"]
    r = _run(cmd)
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S)
    if not m:
        raise AudioRejected("measure_failed", "Mesure de volume impossible.")
    data = json.loads(m.group(0))
    out = {k: float(v) if v not in ("-inf", "inf") else float(v.replace("inf", "Infinity")) for k, v in data.items()
           if k in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")}
    out["duration_s"] = dur
    out["looped"] = bool(loops)
    return out


def compute_peaks(path: Path, buckets: int = PEAK_BUCKETS) -> list[float]:
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                       capture_output=True, timeout=60)
    samples = np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32)
    if samples.size == 0:
        return [0.0] * buckets
    chunks = np.array_split(np.abs(samples), buckets)
    vals = np.array([c.max() if c.size else 0.0 for c in chunks])
    top = vals.max() or 1.0
    return [round(float(v / top), 3) for v in vals]


def fingerprint(path: Path) -> str | None:
    if not shutil.which("fpcalc"):
        return None
    r = _run(["fpcalc", "-raw", "-json", "-length", "30", str(path)], timeout=60)
    if r.returncode != 0:
        return None
    try:
        fp = json.loads(r.stdout).get("fingerprint")
    except json.JSONDecodeError:
        return None
    return ",".join(str(x) for x in fp) if fp else None


def process(src: Path, workdir: Path | None = None) -> ProcessedAudio:
    """Valide puis transforme `src` en MP3 normalisé. Le fichier source n'est jamais servi."""
    validate(src)
    tmp = Path(workdir or tempfile.mkdtemp(prefix="sfy-"))
    tmp.mkdir(parents=True, exist_ok=True)
    trimmed = tmp / "trimmed.wav"
    sil = f"silenceremove=start_periods=1:start_threshold={SILENCE_DB}dB:start_silence=0.05"
    r = _run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-vn", "-map_metadata", "-1",
              "-af", f"{sil},areverse,{sil},areverse,aresample=44100", "-ac", "2", "-c:a", "pcm_s16le", str(trimmed)])
    if r.returncode != 0 or not trimmed.exists():
        raise AudioRejected("decode_failed", "Décodage impossible.")
    dur = _duration(trimmed)
    if dur < 0.05:
        raise AudioRejected("silent", "Le son est vide ou silencieux.")
    if dur > settings.max_duration_s:
        raise AudioRejected("too_long", f"Son trop long après rognage ({dur:.1f} s, maximum {settings.max_duration_s:.0f} s).")

    m = measure_loudness(trimmed)
    if not math.isfinite(m["input_i"]) or m["input_i"] < -70:
        raise AudioRejected("silent", "Le son est silencieux.")

    out = tmp / "out.mp3"
    tp_lin = round(10 ** (settings.true_peak_db / 20), 4)
    if m["looped"]:
        gain = settings.target_lufs - m["input_i"]
        af = f"volume={gain:.2f}dB,alimiter=limit={tp_lin}:level=false:attack=1:release=50"
    else:
        af = (f"loudnorm=I={settings.target_lufs}:TP={settings.true_peak_db}:LRA=11"
              f":measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
              f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true,"
              f"alimiter=limit={tp_lin}:level=false")
    r = _run(["ffmpeg", "-y", "-v", "error", "-i", str(trimmed), "-af", f"{af},aresample=44100",
              "-map_metadata", "-1", "-c:a", "libmp3lame", "-q:a", "2", str(out)])
    if r.returncode != 0 or not out.exists():
        raise AudioRejected("encode_failed", "Encodage impossible.")

    final = measure_loudness(out)
    return ProcessedAudio(
        mp3_path=out,
        duration_ms=int(round(_duration(out) * 1000)),
        loudness_lufs=round(final["input_i"], 2),
        true_peak_db=round(final["input_tp"], 2),
        peaks=compute_peaks(out),
        fingerprint=fingerprint(out),
        sha256_original=sha256_file(src),
        sha256_normalized=sha256_file(out),
    )
