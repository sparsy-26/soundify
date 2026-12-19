# Feuille de route

## Vague 1 — MVP local · *code terminé, `docker compose up` à vérifier hors bac à sable*
- [x] Import MP3/WAV/OGG/FLAC, validation stricte (10 Mo, 30 s, type réel par en-têtes + ffprobe)
- [x] Rognage des silences, normalisation −14 LUFS, waveform pré-calculée
- [x] Page `/s/<slug>` : lecteur clavier, waveform, licence + auteur visibles, copier le lien
- [x] Recherche plein texte (titre, tags, description), radar « recherches sans résultat »
- [x] ≥ 100 sons publics avec preuve de licence
- [x] Tests automatisés verts (pytest + e2e Playwright)
- [ ] `docker compose up` sur machine vierge (impossible dans l'environnement de session, voir ADR-006)
- [x] Licence du code : AGPL-3.0 + CLA (ADR-008)
- [x] Mise en ligne statique : https://sparsy-26.github.io/soundify/ (ADR-009)
- [x] Recréations CC0 des sons « memes » non protégés (15 générateurs)

## Vague 2 — Partage partout
- [ ] `/s/<slug>.mp3` *(déjà servi)*, vidéo MP4 (waveform animée + titre)
- [ ] Open Graph, Twitter Player Card, oEmbed, `/embed/<slug>`
- [ ] Vérification réelle des aperçus (URL publique disponible depuis le 2026-12-19)

## Vague 3 — Communauté
- [ ] Comptes, favoris, soundboards, likes, signalement, file de modération
- [ ] Formulaire de retrait public, journal des retraits, textes juridiques (n°3)
- [ ] Import public (n°4)

## Vague 4 — Ouverture
- [ ] API OpenAPI, packs exportables, guide d'auto-hébergement, ActivityPub (optionnel)
