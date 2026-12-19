# Sources d'ingestion

| Source | Statut | Licences gardées | Règle |
|---|---|---|---|
| Soundify Originals (synthèse) | active | CC0 | générés par le projet, preuve = générateur + graine + commit |
| Wikimedia Commons (API) | active | CC0, CC BY, CC BY-SA ; « PD » → quarantaine | licence lue fichier par fichier dans `extmetadata` |
| NASA images-api (sans clé) | active, 0 son retenu | PD-NASA | crédits tiers exclus ; seuls les fichiers ≤ 600 Ko (≈30 s) sont téléchargés. Le catalogue audio actuel (≈140 items) ne contient que des podcasts et des retransmissions longues |
| Internet Archive | active, toujours en quarantaine | CC0, PDM, CC BY | licence auto-déclarée |
| OpenGameArt | **non branchée** | CC0 / CC BY | pas d'API documentée ; à faire avec un parseur respectueux (session suivante) |
| Freesound | **bloquée** | CC0, CC BY | clé d'API = point de contrôle n°1 |
| Pixabay | **refusée** (2026-12-19) | — | licence Pixabay : redistribution « standalone » interdite, incompatible avec une page par son |
| soundinstants.com | **refusée** (2026-12-19) | — | CGU interdisant la reproduction, protection anti-bot (Cloudflare), nombreux sons protégés (extraits de films, voix, marques). Alternative : recréations CC0 génériques dans Soundify Originals |

**Liste noire (jamais)** : Pixabay, soundinstants.com, BBC Sound Effects, Mixkit, Zapsplat, Myinstants, Blerp, YouTube/TikTok, sons de marque (filtre d'hôtes dans `ingest/sources.py`).

## Comptage
Voir `SESSION_REPORT.md` (chiffres de la session du 2026-12-19) ou `python -m soundify.cli stats`.
