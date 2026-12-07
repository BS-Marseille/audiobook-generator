# 0001 — Un seul dépôt pour le web, l'ETL et l'IA

Date : 2026-12-07 — Statut : adoptée

## Contexte
L'ancien dépôt (AudioBook_AGen_AI) servait aux essais. On repart sur un dépôt propre pour le vrai projet,
avec trois équipes (dev, data, IA).

## Décision
Un seul dépôt (monorepo) :
- tout part dans le même Docker Compose ;
- une modification qui touche deux parties passe dans une seule PR ;
- chaque équipe a son dossier, et `CODEOWNERS` impose la relecture de l'équipe propriétaire ;
- le modèle d'IA est un service séparé, appelé par API depuis le web ; le web n'importe jamais de code
  depuis `ia/` ;
- les parties communiquent uniquement par ce qui est défini dans `contracts/` ;
- chaque dossier a ses propres dépendances.

## Conséquences
- Branches courtes préfixées par la partie (`web/…`, `etl/…`, `ia/…`). Branches permanentes : voir la décision 0002.
- Nom provisoire du dépôt : `audiobook-generator` (nom de l'appli à venir, peut-être « Sonolivre » ;
  renommer le dépôt ne casse pas les liens).
