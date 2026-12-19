# Journal d'exploitation

- **2026-12-19 15:28** — Docker installé dans l'environnement de session mais inutilisable (`iptables: Permission denied`, puis `unshare: operation not permitted`). Contournement non tenté (bac à sable). Alternative : Postgres 16 + ffmpeg en natif. Voir ADR-006.
- **2026-12-19 15:37** — NASA images-api : les recherches audio filtrées par année renvoient 0 résultat ; le catalogue audio courant ne contient que des épisodes de podcast et des retransmissions de lancement (trop longs). L'accès direct à `images-assets.nasa.gov/.../collection.json` d'un ancien identifiant renvoie `AccessDenied`. Aucun contournement.
- **2026-12-19 15:41** — Wikimedia : certains OGG contiennent un flux « data » (Ogg Skeleton) → rejetés à tort. Correctif : flux de données tolérés (ignorés au transcodage).
- **2026-12-19 15:47** — « Taco Bell Bong » importé comme « Public domain » depuis Commons. Mis en quarantaine ; règle ADR-004(b) ajoutée et appliquée rétroactivement (3 sons).
- Freesound non utilisé : pas de clé (point de contrôle n°1).
