# audiobook-generator

Générateur de livres audio de qualité pour les bibliothèques sonores : extraction des textes (ETL),
synthèse vocale (IA) et application web Django de production et d'envoi.

## Organisation du dépôt

Un seul dépôt pour tout le projet (voir [la décision](docs/decisions/0001-monorepo.md)).

| Dossier | Rôle | Équipe |
|---|---|---|
| [`web/`](web/) | Application Django : front et back | dev |
| [`etl/`](etl/) | Extraction PDF/EPUB → texte propre | data |
| [`ia/`](ia/) | Service de synthèse vocale exposé par API | IA |
| [`contracts/`](contracts/) | Contrats partagés : API du service IA, format des livres | les trois |
| [`infra/`](infra/) | docker-compose, Dockerfiles, déploiement | |
| [`docs/`](docs/) | Architecture, décisions, guide de contribution | |

Deux règles :
- chaque dossier a ses propres dépendances (son `requirements.txt` ou `pyproject.toml`) ;
- les parties communiquent **uniquement** à travers ce qui est défini dans `contracts/`. Le web n'importe
  jamais de code depuis `ia/` : il appelle le service IA par son API.

## Où en est chaque équipe

Chaque équipe tient sa roadmap (fait, en cours, reste à faire) dans son dossier :
[web](web/ROADMAP.md) · [etl](etl/ROADMAP.md) · [ia](ia/ROADMAP.md).

## Démarrer

```bash
cp .env.example .env   # puis remplir les valeurs
```

Le `.env` à la racine est commun aux briques du projet. Les paramètres Jan de la
partie IA (`OPENAI_BASE_URL`, `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPENAI_MAX_TOKENS`) figurent aussi dans
`.env.example` ; les scripts IA les chargent automatiquement. Conserver les
valeurs Django et de base de données déjà configurées.

Le lancement par Docker Compose arrive avec `infra/`.

## Contribuer

Voir [docs/contribuer.md](docs/contribuer.md) :
- `main` (stable) et `dev` (travail commun) ;
- une branche courte par tâche depuis `dev`, nommée `<partie>/<type>/<fonctionnalité>/<personne>` ;
- une validation par l'autre membre de l'équipe pour entrer dans `dev`, deux pour passer en `main`.

## Licence

Copyright Damien Molinieres. Code publié sous la licence
[PolyForm Strict 1.0.0](LICENSE) (texte officiel en anglais, qui seul fait foi).

**Permis** : installer et utiliser le logiciel pour un usage personnel ou non commercial
(étude, essai, loisir), ou au sein d'un organisme non commercial (association, établissement
d'enseignement, service public).

**Interdit sans autorisation écrite** :
- tout usage commercial, dont la vente du logiciel ou d'un service fondé sur lui ;
- la modification du code et la publication d'une version modifiée ;
- la redistribution du logiciel.

**Licence commerciale, autorisation de modifier ou de redistribuer** : ouvrez une
[issue](https://github.com/BS-Marseille/audiobook-generator/issues) pour nous contacter.
Une idée d'amélioration est la bienvenue par le même moyen ; si nous la reprenons, nous citerons
son auteur.
