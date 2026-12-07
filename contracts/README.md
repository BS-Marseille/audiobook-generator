# contracts — contrats partagés

Le seul point de passage entre `web/`, `etl/` et `ia/`. Une partie ne dépend jamais du code d'une autre :
elle dépend de ce qui est décrit ici.

À venir :
- **API du service IA** (appelée par le web) — idéalement un fichier OpenAPI ;
- **format des livres** (sortie de l'ETL, entrée de l'IA) — chapitres, découpage, métadonnées.

Toute modification ici est relue par les trois équipes (voir `.github/CODEOWNERS`).
