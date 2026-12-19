# Confiance et sécurité

## Licences
- Liste blanche : CC0, PDM, domaine public (NASA, ou vérifié), CC BY 1.0–4.0, CC BY-SA 1.0–4.0. Refus : NC, ND, inconnue.
- Preuve obligatoire (`license_proof`, JSON brut horodaté). Licence, auteur et attribution affichés sur chaque page.
- CC BY-SA : la version normalisée est une œuvre dérivée, elle reste sous CC BY-SA.

## Quarantaine (invisible du public jusqu'à `cli approve`)
1. Internet Archive (licence auto-déclarée)
2. Wikimedia « domaine public » générique
3. Mots à risque : marques, franchises, médias commerciaux (`library.RISK_WORDS`)
4. Correspondance avec un son retiré (SHA-256 brut, SHA-256 normalisé, Chromaprint)

## Retrait (testé de bout en bout : `tests/test_library.py::test_takedown_end_to_end_blocks_reupload`)
`cli remove <slug> "motif"` → statut `removed`, fichier supprimé, entrée au journal, empreintes conservées → toute remise en ligne part en quarantaine.
Limite connue : Chromaprint discrimine mal les clips de quelques secondes ; la comparaison exacte n'attrape pas un son ré-encodé. Revue humaine nécessaire.

## Sécurité web
CSP stricte sans script tiers, `X-Frame-Options: DENY`, `nosniff`, CORS fermé par défaut, CSRF sur l'import, rate limiting (recherche 60/min/IP, import 20/h/IP, en mémoire : à déplacer dans Postgres/Redis si plusieurs instances). Le fichier importé n'est jamais servi : tout est ré-encodé, métadonnées supprimées.

## Accessibilité
Navigation clavier complète (Tab, Entrée/Espace, flèches, Début/Fin), slider ARIA avec texte de position, lien d'évitement, focus visible, contraste du texte ≥ AA (violet #4c1d95 sur blanc), description textuelle de chaque son.
