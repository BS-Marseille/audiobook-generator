# Contribuer

## Branches
Deux branches permanentes, où l'on ne pousse jamais directement :
- `main` : la version stable ;
- `dev` : la branche de travail commune, où arrivent les tâches terminées.

Pour chaque tâche, une branche courte **partant de `dev`**, nommée ainsi :

```
<partie>/<type>/<fonctionnalité>/<personne>
```

| Élément | Valeurs |
|---|---|
| partie | `web`, `etl`, `ia`, `contracts`, `infra`, `docs` |
| type | `dev` (développement), `test` (tests), `fix` (correction) |
| fonctionnalité | quelques mots en minuscules, reliés par des tirets |
| personne | le pseudo GitHub de la personne, en minuscules |

Exemples : `web/dev/page-catalogue/damien-13`, `etl/test/parseur-epub/<pseudo>`,
`ia/fix/coupure-fin-de-phrase/<pseudo>`.

Pas de branche permanente par équipe : elle s'écarterait de `dev` et la fusion deviendrait pénible.
Ce sont les dossiers et le fichier `CODEOWNERS` qui séparent les équipes.

## Valider une tâche (PR vers `dev`)
- La personne qui a fait le travail pousse sa branche et ouvre une PR vers `dev`.
- **Une approbation** suffit, venant :
  - d'un autre membre de l'équipe propriétaire du dossier (dans une équipe de deux, chacun relit l'autre),
  - ou de l'administrateur du dépôt.
- On ne valide jamais sa propre PR (GitHub l'interdit).
- Une modification qui touche deux parties (ex. un contrat et le web qui l'utilise) passe dans **une seule** PR.
- Après la fusion, supprimer la branche de tâche (bouton **Delete branch** de la PR).

## Passer en version stable (PR de `dev` vers `main`)
- Quand un ensemble est stable, une PR de `dev` vers `main`.
- **Deux approbations** de personnes différentes sont nécessaires.
- Fusionner avec **Create a merge commit**, et **ne pas supprimer `dev`** après la fusion.

Les règles appliquées sur GitHub sont décrites dans [regles-github.md](regles-github.md).

## CI (vérifications automatiques)
À chaque PR vers `dev` ou `main`, GitHub lance [.github/workflows/ci.yml](../.github/workflows/ci.yml) :
- **Nom de branche** : vers `dev`, le format `<partie>/<type>/<fonctionnalité>/<personne>` ;
  vers `main`, uniquement depuis `dev` ;
- **Fichiers interdits** : secrets (`.env`), audio, poids de modèles, livres EPUB, bases de données,
  dossiers de données, fichiers de plus de 5 Mo ;
- **Python** (web, etl, ia) : style et erreurs avec `ruff` (règles dans `ruff.toml`), tests avec `pytest`,
  et `manage.py check` pour Django ;
- **Docker Compose** : le fichier de `infra/` est valide.

Une PR ne peut être fusionnée que si **Résultat du CI** est vert. Avant de pousser, on peut lancer
dans le dossier de sa partie :

```bash
ruff check . && ruff format --check . && pytest
```

## Roadmap par équipe
Chaque équipe met à jour le `ROADMAP.md` de son dossier (`web/`, `etl/`, `ia/`) dans la même PR que le
travail : ce qui est fait, ce qui est en cours, ce qui reste à faire, ce qui bloque.

## Licence et contributions
Le code est publié sous la licence [PolyForm Strict 1.0.0](../LICENSE), au nom de Damien Molinieres.
Les membres du projet sont autorisés à modifier le code dans ce dépôt pour y contribuer.

En proposant une contribution (commit, branche ou PR), vous acceptez qu'elle soit publiée sous la
licence du projet, et que Damien Molinieres puisse l'utiliser, la modifier et la distribuer sous toute
licence, y compris une licence commerciale. Vous gardez votre nom dans l'historique.

## Ce qui ne va jamais dans le dépôt
- les secrets (`.env`) : seul `.env.example` est commité ;
- les poids des modèles et les fichiers audio ;
- les données brutes ou produites par l'ETL.
