-- Soundify : schéma initial (vague 1)
-- array_to_string n'est pas IMMUTABLE : enveloppe dédiée pour la colonne générée de recherche
CREATE OR REPLACE FUNCTION sfy_tags_text(text[]) RETURNS text
    LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$ SELECT coalesce(array_to_string($1, ' '), '') $$;
CREATE TABLE IF NOT EXISTS sounds (
    id                 BIGSERIAL PRIMARY KEY,
    slug               TEXT NOT NULL UNIQUE,
    title              TEXT NOT NULL,
    description        TEXT NOT NULL DEFAULT '',          -- description textuelle (accessibilité)
    tags               TEXT[] NOT NULL DEFAULT '{}',
    duration_ms        INTEGER NOT NULL,
    -- Licence : toujours renseignée, toujours affichée
    license            TEXT NOT NULL,                      -- code SPDX-like : CC0-1.0, PD-NASA, PDM-1.0, CC-BY-4.0, CC-BY-SA-4.0…
    license_url        TEXT NOT NULL,
    author             TEXT NOT NULL,
    author_url         TEXT,
    attribution        TEXT NOT NULL DEFAULT '',          -- ligne d'attribution prête à afficher
    -- Provenance et preuve
    source             TEXT NOT NULL,                      -- originals | wikimedia | nasa | internet_archive | upload
    source_id          TEXT NOT NULL,
    source_url         TEXT,
    license_proof      JSONB NOT NULL,                     -- instantané brut des métadonnées de licence de la source
    proof_fetched_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- Modération
    status             TEXT NOT NULL CHECK (status IN ('public', 'quarantine', 'removed')),
    quarantine_reason  TEXT,
    -- Traitement audio
    sha256_original    TEXT NOT NULL,
    sha256_normalized  TEXT NOT NULL,
    fingerprint        TEXT,                               -- Chromaprint (fpcalc -raw)
    loudness_lufs      REAL,
    true_peak_db       REAL,
    peaks              JSONB NOT NULL,                     -- waveform pré-calculée (0..1)
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    search             TSVECTOR GENERATED ALWAYS AS (
        setweight(to_tsvector('simple'::regconfig, coalesce(title, '')), 'A') ||
        setweight(to_tsvector('simple'::regconfig, sfy_tags_text(tags)), 'B') ||
        setweight(to_tsvector('simple'::regconfig, coalesce(description, '')), 'C')
    ) STORED,
    UNIQUE (source, source_id)
);
CREATE INDEX IF NOT EXISTS sounds_search_idx ON sounds USING GIN (search);
CREATE INDEX IF NOT EXISTS sounds_status_idx ON sounds (status, created_at DESC);
CREATE INDEX IF NOT EXISTS sounds_sha_idx ON sounds (sha256_original);

-- Radar mèmes (signal interne uniquement) : recherches sans résultat
CREATE TABLE IF NOT EXISTS search_misses (
    query       TEXT PRIMARY KEY,
    hits        INTEGER NOT NULL DEFAULT 1,
    first_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Journal d'ingestion (traçabilité, rejets compris)
CREATE TABLE IF NOT EXISTS ingest_log (
    id          BIGSERIAL PRIMARY KEY,
    at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    source      TEXT NOT NULL,
    source_id   TEXT NOT NULL,
    outcome     TEXT NOT NULL,      -- public | quarantine | rejected | skipped
    reason      TEXT
);
