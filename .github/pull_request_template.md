## Quoi
<!-- En une ou deux phrases : ce que change cette PR. -->

## Pourquoi
<!-- Le besoin ou le problème. Lien vers le ticket s'il y en a un. -->

## Parties touchées
- [ ] `web/`
- [ ] `etl/`
- [ ] `ia/`
- [ ] `contracts/` (prévenir les autres équipes)
- [ ] `infra/`
- [ ] `docs/`

## Comment vérifier
<!-- Les commandes ou étapes pour constater que ça marche. -->

## Points d'attention
- [ ] Le CI passe (`ruff check .`, `ruff format --check .`, `pytest` lancés en local)
- [ ] Aucun secret, poids de modèle ni fichier audio dans la PR
- [ ] Si un contrat change : les parties qui l'utilisent sont mises à jour dans cette même PR
- [ ] La doc est à jour (`docs/`, README du dossier)
