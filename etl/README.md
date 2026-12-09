# etl — extraction des textes (équipe data)

Transforme les livres sources (PDF, EPUB) en texte propre, prêt pour la synthèse vocale.

- Dépendances propres à ce dossier : `requirements.txt`..
- Le texte produit suit le **format des livres** défini dans [`contracts/`](../contracts/).
- Données hors du dépôt : `etl/data/raw/` (sources), `etl/data/processed/` (sorties).
