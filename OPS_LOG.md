# Journal d'exploitation

- **2026-12-19 15:28** — Docker installé dans l'environnement de session mais inutilisable (`iptables: Permission denied`, puis `unshare: operation not permitted`). Contournement non tenté (bac à sable). Alternative : Postgres 16 + ffmpeg en natif. Voir ADR-006.
- **2026-12-19 15:37** — NASA images-api : les recherches audio filtrées par année renvoient 0 résultat ; le catalogue audio courant ne contient que des épisodes de podcast et des retransmissions de lancement (trop longs). L'accès direct à `images-assets.nasa.gov/.../collection.json` d'un ancien identifiant renvoie `AccessDenied`. Aucun contournement.
- **2026-12-19 15:41** — Wikimedia : certains OGG contiennent un flux « data » (Ogg Skeleton) → rejetés à tort. Correctif : flux de données tolérés (ignorés au transcodage).
- **2026-12-19 15:47** — « Taco Bell Bong » importé comme « Public domain » depuis Commons. Mis en quarantaine ; règle ADR-004(b) ajoutée et appliquée rétroactivement (3 sons).
- Freesound non utilisé : pas de clé (point de contrôle n°1).
- **2026-12-19 16:41** — Mise en ligne (point de contrôle n°2 validé par l'humain) : dépôt public https://github.com/sparsy-26/soundify (main + tag v0.1.0), site statique sur la branche `gh-pages` → https://sparsy-26.github.io/soundify/ (194 sons, 24,7 Mo). Pousse via une deploy key temporaire, supprimée ensuite. Test e2e sur l'URL publique : GitHub sert les MP3 en `audio/mp3` (pas `audio/mpeg`) → test assoupli, sans effet pour les navigateurs.
- **2026-12-19 16:45** — Recréations CC0 de sons populaires (15 générateurs, 42 variantes). Refusé : voix (« bruh », « fahhh », rires, bébé, foule), cris d'animaux réels, jingles et répliques de films/séries/marques. 3 « boom grave » mis en quarantaine par le filtre de mots à risque (tag « vine boom », nom de marque) : tag retiré, puis validés. Échantillon de volume : écart max 1,43 LU (son ancien plafonné par le true-peak).

