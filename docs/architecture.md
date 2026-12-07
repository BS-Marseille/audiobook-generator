# Architecture

```
  PDF / EPUB ──▶ etl/ ──▶ texte au format des livres (contracts/)
                                   │
                                   ▼
  utilisateur ──▶ web/ (Django) ──API (contracts/)──▶ ia/ (service TTS) ──▶ audio
                     │
                     └──▶ production et envoi aux bibliothèques sonores
```

- **etl/** produit un texte propre, découpé selon le format des livres décrit dans `contracts/`.
- **ia/** est un service séparé : il reçoit du texte et rend de l'audio, par une API HTTP.
- **web/** pilote la production : il appelle le service IA par son API, sans jamais importer son code.
- Tout tourne ensemble dans un même Docker Compose (`infra/`).

À compléter au fil des décisions (voir `docs/decisions/`).
