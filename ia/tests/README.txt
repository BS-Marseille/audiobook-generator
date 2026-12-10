72 tests unitaires, dont les 46 tests métier initiaux.
Exécution depuis ia/ avec python -m pytest ; aucun modèle ni téléchargement pour les tests unitaires.
Test fonctionnel réel : python src/test_fonctionnel_annotator.py.
Évaluation des faiblesses connues : ajouter --evaluation, avec --report chemin/rapport.json pour garder les résultats.
Un repli neutre ne valide jamais ces tests fonctionnels. Les critères historiques sont dans fixtures/sous_texte.json.
Référence du 10/12/2026 : Jan / Qwen3-4B-4bit, 7/7 critères, aucun rejet JSON ni repli neutre.
Le sous-texte de trahison autorise notamment neutre ; ce contrôle refuse des contresens ciblés, sans évaluer toute la nuance émotionnelle.
