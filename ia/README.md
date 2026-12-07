# ia — service de synthèse vocale (équipe IA)

Service TTS séparé, exposé par une API HTTP et appelé par le web.

- Dépendances propres à ce dossier : `requirements.txt`.
- L'API du service est décrite dans [`contracts/`](../contracts/) : toute modification de l'API passe
  d'abord par le contrat.
- Poids des modèles et sorties audio hors du dépôt : `ia/models/`, `ia/checkpoints/`, `*.pt`, `*.wav`, etc.
