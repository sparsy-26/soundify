# Soundify — le Giphy du son

Plateforme open source, gratuite et auto-hébergeable : chaque son court a une URL (`/s/<slug>`) qui s'écoute partout, sans compte. **Chaque son affiche sa licence et son auteur.**

## Démarrer

```bash
cp .env.example .env          # changez POSTGRES_PASSWORD
docker compose up --build     # app sur http://localhost:8000, worker d'ingestion en tâche de fond
```

Le worker importe au premier démarrage les sons « Soundify Originals » (CC0, générés localement, sans réseau) puis les sources libres en liste blanche (Wikimedia Commons, NASA, Internet Archive → quarantaine), et repasse toutes les 24 h.

## Tests

```bash
docker compose --profile test run --rm tests                 # tests Python (base soundify_test)
node tests/e2e/player.mjs http://localhost:8000 <slug>       # lecteur, clavier, copie du lien (Playwright)
```

## Administration

```bash
docker compose exec app python -m soundify.cli stats              # sons par source / licence / statut
docker compose exec app python -m soundify.cli quarantine         # sons en attente de validation humaine
docker compose exec app python -m soundify.cli approve <slug>     # publier après vérification
docker compose exec app python -m soundify.cli remove <slug> "motif"   # retrait (bloque la remise en ligne)
docker compose exec app python -m soundify.cli misses             # recherches sans résultat = sons à recréer
docker compose exec app python -m soundify.cli verify-loudness 10 # contrôle −14 LUFS sur 10 sons au hasard
```

## Fichiers de pilotage
`ROADMAP.md`, `DECISIONS.md` (ADR), `TRUST_AND_SAFETY.md`, `INGESTION_SOURCES.md`, `OPS_LOG.md`, `SESSION_REPORT.md`.

## Licence du code
**Non encore choisie** (point de contrôle humain n°5, recommandation : AGPL-3.0). Les sons gardent chacun leur propre licence.
