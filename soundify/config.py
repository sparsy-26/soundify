import os
from dataclasses import dataclass, field
from pathlib import Path


def _list(v: str) -> list[str]:
    return [x.strip() for x in v.split(",") if x.strip()]


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: os.environ.get(
        "DATABASE_URL", "postgresql://soundify:soundify@localhost:5432/soundify"))
    media_dir: Path = field(default_factory=lambda: Path(os.environ.get("MEDIA_DIR", "./data/media")))
    base_url: str = field(default_factory=lambda: os.environ.get("BASE_URL", "http://localhost:8000").rstrip("/"))
    # AGPL-3.0, article 13 : lien vers le code source exécuté, affiché sur chaque page
    source_url: str = field(default_factory=lambda: os.environ.get("SOURCE_URL", "https://github.com/sparsy-26/soundify"))
    # Import manuel désactivé tant qu'aucun jeton admin n'est défini (l'import public = vague 3, point de contrôle n°4)
    admin_token: str = field(default_factory=lambda: os.environ.get("ADMIN_TOKEN", ""))
    cors_origins: list[str] = field(default_factory=lambda: _list(os.environ.get("CORS_ORIGINS", "")))
    max_bytes: int = int(os.environ.get("MAX_UPLOAD_BYTES", 10 * 1024 * 1024))
    max_duration_s: float = float(os.environ.get("MAX_DURATION_S", 30))
    target_lufs: float = float(os.environ.get("TARGET_LUFS", -14))
    true_peak_db: float = float(os.environ.get("TRUE_PEAK_DB", -1))
    search_rate_per_min: int = int(os.environ.get("SEARCH_RATE_PER_MIN", 60))
    upload_rate_per_hour: int = int(os.environ.get("UPLOAD_RATE_PER_HOUR", 20))
    user_agent: str = os.environ.get(
        "INGEST_USER_AGENT", "SoundifyIngest/0.1 (+https://github.com/soundify; self-hosted)")


settings = Settings()
