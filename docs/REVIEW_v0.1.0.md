# Relecture indépendante — v0.1.0 (2026-12-19)

Relecteur : sous-agent indépendant (n'a pas écrit le code), sur le commit 933cc57.

| Point | Gravité | Statut |
|---|---|---|
| `sources.py` : `force_quarantine` passé deux fois → SyntaxError, worker cassé | **Bloquant** | Corrigé (0ebf0ba) + test `tests/test_ingest.py` + `python -m soundify.ingest --source originals --limit 1` OK |
| `author_url` / `source_url` non filtrés dans `href` | Mineur | Corrigé : filtre `safe_url` (http/https seulement) + test |
| Prononciation Lingua Libre publique | Mineur | Retirée (`cli remove`), exclue à l'ingestion |
| Contraste de la waveform < 3:1 | Mineur | Corrigé (#8b8599 sur blanc) |
| Espace/Entrée sur le slider lance la lecture | Mineur | Corrigé : slider = flèches, Début/Fin, PgPréc/PgSuiv |
| Erreur de lecture non annoncée | Mineur | Corrigé : message `role="alert"` |
| `jump()` à 0 sans durée chargée | Mineur | Corrigé : repli sur `aria-valuemax` |
| `HEAD /s/…mp3` → 405 | Mineur | Corrigé |
| `search_misses` sans plafond, limiteur en mémoire sans purge | Mineur | Ouvert (vague 4 : rate limiting persistant) |
| Import en quarantaine renvoie 202 sur page d'erreur ; `compute_peaks` sans vérif du code retour ; pas de `raise_for_status` sur les sous-catégories Commons ; deps de dev dans l'image | Mineur | Ouvert, noté pour la session suivante |
| `docker compose up` jamais testé sur machine vierge | Réserve | Ouvert (ADR-006) |

**Verdict après correctifs : aucun point bloquant ouvert.**
