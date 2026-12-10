# Roadmap — IA (équipe IA)

Tenue par l'équipe. À mettre à jour dans la même PR que le travail.

## Fait
- 2026-12-10 — Audit avant intégration : test fonctionnel durci pour refuser les replis neutres, scène historique de sous-texte conservée avec sept critères d’évaluation réels. Trois tests supplémentaires protègent le contrôle fonctionnel et la présence du contexte. Validation : 72 tests, deux formats réels et 7/7 critères historiques via Jan/4B, sans rejet ni repli neutre.
- 2026-12-10 — Raisonnement LLM autorisé : bloc think complet séparé de la réponse finale, JSON toujours strictement validé. Budget de sortie configurable dans le .env, erreur explicite sur réflexion ou réponse tronquée. Prompts et règles métier inchangés.
- 2026-12-10 — Configuration Jan ajoutée au .env.example commun à la racine. Chargement du .env local par python-dotenv dans les scripts IA, sans écraser les variables du terminal ; modèle configurable et priorité des arguments conservée.
- 2026-12-10 — Appel LLM via API locale compatible OpenAI dans lib/api/llm.py. Jan/MLX par défaut ; préparation automatique d’Ollama et de Qwen3 4B uniquement sur choix explicite de son URL locale. Plus de worker MLX ni de dépendances moteur dans le projet. Règles et prompts préservés ; format GGUF Ollama distingué du modèle MLX.
- 2026-12-10 — Simplification : lexique dans data/, fonctions de coordination regroupées dans annotator.py, types définis avec les segments, un seul main.py. Retrait de pipeline.py, types.py, __main__.py et py.typed ; logique et prompts conservés.
- 2026-12-10 — Module texte dans src/lib/text/annotator, point d’entrée src/main.py et test fonctionnel voisin utilisant le vrai 4B. Architecture IA conservée, sans empaquetage. Suite de 46 tests sous tests/, environnement Conda existant et sélection d’un autre Python possible.
- 2026-12-09 — Structure initiale des dossiers : src/lib/api, quality, text, audio et tests, avec leurs descriptions. Aucun code ajouté.
<!-- - AAAA-MM-JJ — ce qui a été livré (lien vers la PR) -->

## En cours
<!-- - qui — sur quoi — branche -->

## Reste à faire
<!-- - par ordre de priorité -->

## Bloqué / questions
<!-- - ce qui attend une autre équipe ou une décision -->
