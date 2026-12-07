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

Le lancement par Docker Compose arrive avec `infra/`.

## Contribuer

Voir [docs/contribuer.md](docs/contribuer.md) :
- `main` (stable) et `dev` (travail commun) ;
- une branche courte par tâche depuis `dev`, nommée `<partie>/<type>/<fonctionnalité>/<personne>` ;
- une validation par l'autre membre de l'équipe pour entrer dans `dev`, deux pour passer en `main`.
