# Décisions (format ADR)

## ADR-001 — Stack : Python/FastAPI + Postgres + ffmpeg, sans framework JS
- **Statut** : acceptée (2026-12-19)
- **Contexte** : MVP auto-hébergeable, peu de dépendances, traitement audio lourd côté serveur.
- **Décision** : FastAPI + Jinja2 (rendu serveur), Postgres 16 (recherche plein texte `tsvector`, préfixes), ffmpeg (validation, rognage, loudnorm, MP3), Chromaprint (`fpcalc`), stockage fichiers sur volume local. JavaScript maison de ~80 lignes, aucun script tiers (CSP `script-src 'self'`).
- **Conséquences** : une seule image Docker pour app, worker et tests. MinIO/S3 reporté : un volume suffit en vague 1 ; l'abstraction `media_path()` permettra de le brancher.

## ADR-002 — Normalisation : loudnorm 2 passes à −14 LUFS, −1 dBTP, repli pour sons courts
- **Statut** : acceptée
- **Décision** : rognage des silences (seuil −50 dB) puis loudnorm 2 passes linéaire + limiteur. Sous 3 s la mesure intégrée EBU R128 est peu fiable : le son est mesuré **en boucle** (≥ 3 s), puis on applique un gain fixe + limiteur.
- **Conséquences** : certains sons très crêtés restent sous −14 LUFS car le limiteur prime sur la cible (le true peak n'est jamais dépassé). Contrôle : `cli verify-loudness`.

## ADR-003 — Preuve de licence = instantané JSON brut de la source
- **Statut** : acceptée
- **Décision** : chaque son stocke `license_proof` (métadonnées brutes de l'API au moment de l'import + date). Pas de preuve → refus. Licences hors liste blanche (NC, ND, inconnues) → refus.

## ADR-004 — Quarantaine par défaut des sources à licence auto-déclarée
- **Statut** : acceptée
- **Décision** : quarantaine automatique pour (a) Internet Archive (licence déclarée par le déposant), (b) Wikimedia « domaine public » générique (découvert pendant la session : « Taco Bell Bong », logo sonore de marque, était marqué domaine public), (c) mots à risque (marques, franchises, médias), (d) correspondance avec un son retiré (SHA-256 original, SHA-256 normalisé, empreinte Chromaprint).
- **Conséquences** : moins de volume public, zéro son douteux visible.

## ADR-005 — « Soundify Originals » : synthèse procédurale déterministe en CC0
- **Statut** : acceptée
- **Décision** : 35 générateurs (style sfxr : pièce, saut, laser, trombone triste, airhorn, rimshot, criquets…) × variantes, graine stable dérivée de SHA-256. La preuve de licence contient générateur, version, graine et commit : tout son est reproductible à l'identique.

## ADR-006 — Docker indisponible dans l'environnement de la session : validation en natif
- **Statut** : acceptée (contrainte d'environnement)
- **Décision** : le bac à sable interdit `unshare`/iptables, donc aucun conteneur ne peut tourner. Le code est validé en natif (Postgres 16, ffmpeg 6.1, Python 3.12, mêmes versions que l'image) ; `docker compose config` est validé. **Le `docker compose up` sur machine vierge reste à vérifier sur une vraie machine.**

## ADR-007 — Import manuel réservé à l'administrateur
- **Statut** : acceptée
- **Décision** : `/admin/import` n'existe que si `ADMIN_TOKEN` est défini ; CSRF (cookie SameSite=Strict + jeton), limite 20/h. L'import public attend le point de contrôle n°4 (vague 3).

## ADR-008 — Licence du code : AGPL-3.0 + CLA
- **Statut** : acceptée par l'humain (point de contrôle n°5, 2026-12-19)
- **Contexte** : objectif « ouvert à tous, pas de commerce par des tiers sans contrepartie, possibilité pour le fondateur d'en faire une entreprise ».
- **Décision** : AGPL-3.0 (open source approuvée OSI) ; les contributions extérieures passent par un CLA qui laisse le droit d'auteur au contributeur mais permet au mainteneur de proposer d'autres licences (double licence, offre hébergée). Lien « Code source » dans chaque page (article 13).
- **Conséquences** : un tiers peut exploiter Soundify commercialement, mais doit publier tout son code modifié. Certaines entreprises refusent l'AGPL. Le CLA (brouillon) doit être relu avant la première contribution extérieure (point de contrôle n°3).

## ADR-009 — Première mise en ligne : site statique sur GitHub Pages
- **Statut** : acceptée par l'humain (point de contrôle n°2, 2026-12-19)
- **Décision** : `python -m soundify.static_site` exporte les sons **publics** uniquement (pages, MP3, `search.json`, recherche dans le navigateur) vers la branche `gh-pages`, servie à `https://sparsy-26.github.io/soundify/`. Le code source est sur la branche `main`.
- **Limites** : 1 Go de site, ~100 Go/mois de bande passante, usage non commercial (conditions GitHub Pages). Pas d'import, pas de journal des recherches, pas de balises de partage dynamiques. Vague 3 → serveur (Oracle Cloud Always Free).
