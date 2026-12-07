# web — application Django (équipe dev)

Front et back de l'application de production et d'envoi des livres audio.

- Dépendances propres à ce dossier : `requirements.txt`.
- Le web **n'importe jamais de code depuis `ia/` ni `etl/`** : il appelle le service IA par son API,
  telle que décrite dans [`contracts/`](../contracts/).
- Fichiers générés hors du dépôt : `web/media/`, `web/staticfiles/`, bases `*.sqlite3`.
