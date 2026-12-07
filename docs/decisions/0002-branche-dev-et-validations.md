# 0002 — Branche `dev` et règles de validation

Date : 2026-12-07 — Statut : adoptée (complète la décision 0001 sur les branches)

## Décision
- Deux branches permanentes : `main` (stable) et `dev` (travail commun). Aucun push direct sur l'une
  ou l'autre, ni force-push, ni suppression.
- Les tâches partent de `dev` sur une branche courte nommée `<partie>/<type>/<fonctionnalité>/<personne>`
  (ex. `web/dev/page-catalogue/damien-13`, type `dev`, `test` ou `fix`) et y reviennent par PR.
- **PR vers `dev`** : une approbation d'un propriétaire du dossier (l'autre membre de l'équipe) ou de
  l'administrateur.
- **PR de `dev` vers `main`** : deux approbations.
- L'administrateur du dépôt peut valider le travail de tout le monde, mais par défaut ce sont les
  membres de l'équipe qui se relisent entre eux.

## Conséquences
- `CODEOWNERS` désigne, pour chaque dossier, l'équipe concernée et l'administrateur.
- Les équipes GitHub n'existent que dans une organisation : le dépôt doit y être transféré.
- Le dépôt est **public** : les règles de protection marchent ainsi avec l'offre gratuite. Aucun secret,
  livre, audio ni donnée personnelle ne doit jamais y entrer.
- Le détail des réglages est dans [../regles-github.md](../regles-github.md).
