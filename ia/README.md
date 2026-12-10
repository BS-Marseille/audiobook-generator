# ia — service de synthèse vocale (équipe IA)

Le code reste dans l’architecture de la partie IA :

```text
ia/
├── src/
│   ├── main.py                         # Point d’entrée commun
│   ├── test_fonctionnel_annotator.py   # Essai réel du pipeline et du 4B
│   └── lib/
│       ├── text/annotator/            # Segmentation et annotation du texte
│       ├── api/                      # Clients des modèles distants
│       ├── audio/                    # Traitement audio à venir
│       └── quality/                  # Contrôles qualité à venir
├── data/lexique_incises.json         # Données du lexique
├── tests/                            # 46 tests CPU
├── temp/                             # Essais historiques, conservés localement
└── requirements.txt
```

Dans `text/annotator/`, chaque fichier a un rôle :

- `annotator.py` : annotation et fonction publique `annotate_text`.
- `segmenter.py` : découpage du texte et définition d’un segment.
- `lexicon.py` : règles qui utilisent le lexique stocké dans `data/`.
- `worker.py` : processus LLM séparé, pour libérer sa mémoire une fois terminé.
- `__init__.py` : imports publics.

Il n’y a ni fichier `pipeline.py`, ni marqueur d’empaquetage, ni second point
d’entrée. `src/main.py` lit le fichier source et écrit le résultat ; les autres
briques peuvent appeler directement `annotate_text`.

Le module d’annotation prend du texte brut et renvoie des segments structurés.
Il ne produit aucun audio. Aucun changement du parseur, du lexique, des prompts
ou du modèle par défaut `mlx-community/Qwen3-4B-4bit`.

## Environnement et lancement

Utiliser l’environnement Conda existant, depuis la racine du dépôt :

```bash
conda activate audiobook_agent
cd ia
python -m pip install -r requirements.txt
python src/main.py source.txt --output segments.json
```

Le code utilise l’interpréteur Python courant, sans chemin d’environnement imposé.
Un venv classique fonctionne de la même façon. Si le LLM se trouve dans un autre
environnement, ajouter `--python /chemin/vers/python`. Les poids doivent être déjà
en cache local ou accessibles via `--model /chemin/vers/modele` ; le worker reste
hors ligne. MLX nécessite un Mac Apple Silicon. Le parseur seul utilise uniquement
la bibliothèque standard, sans chargement de modèle à l’import.

Depuis `src/main.py`, l’import réutilisable est :

```python
from lib.text.annotator import DEFAULT_MODEL, annotate_text

segments = annotate_text("« Reviens ! hurla-t-il. »", model=DEFAULT_MODEL, strip_incises=False)
```

Depuis un script placé directement dans `ia/`, utiliser
`from src.lib.text.annotator import annotate_text`.

Chaque segment possède exactement `id` (entier positif consécutif), `type`
(`narration`, `dialogue`, `incise`), `text` (chaîne) et `emotion` (preset).
Les neuf presets, exposés par `PRESETS`, sont : `neutre`, `colere`, `chuchotement`,
`tristesse`, `joie`, `peur`, `tension`, `ironie`, `hurle`.
La sortie finale ne contient pas `NEED_LLM`. Un texte vide donne `[]`.

`strip_incises=False` conserve les incises neutres. `True` les retire uniquement
après résolution, réunit les répliques compatibles et renumérote les segments.
Les compléments d’action non reconnus restent intégralement en narration neutre.
`model=` permet de remplacer explicitement le modèle ; `python=` sélectionne
l’interpréteur LLM. `resolver=` permet d’injecter un autre moteur, qui doit résoudre
uniquement `NEED_LLM` sans modifier les IDs, types, textes ou émotions établies.

L’API expose aussi `parse`, `annotate_segments`, `finaliser`, `Segment`, les presets
et les exceptions natives `TypeError` et `ValueError`. Une entrée de mauvais type
lève `TypeError` ; un contrat de segments invalide ou une fusion incompatible lève
`ValueError`. Les erreurs du processus LLM remontent à l’appelant. Une réponse LLM
encore invalide après reprise est résolue en neutre, selon la logique existante.

## Test fonctionnel

Depuis `ia/`, dans l’environnement actif :

```bash
python src/test_fonctionnel_annotator.py
```

Le script appelle réellement le 4B dans les deux modes, affiche les JSON et vérifie
le schéma, les IDs, la conservation du texte, les émotions explicites et le retrait
des incises. Les émotions du passage ambigu sont affichées pour lecture.
Il ne génère ni audio ni fichier de résultat et renvoie une erreur si un contrôle
échoue. L’option `--python /chemin/vers/python` est également disponible.

## Tests et style

Depuis `ia/`, avec les outils de l’environnement actif :

```bash
python -m unittest discover -s tests -p 'test_*.py'
python -m pytest
ruff check --no-cache .
ruff format --no-cache --check .
```

Les 46 tests unitaires ne nécessitent ni modèle ni audio. Les essais de `temp/`
restent hors de cette suite. Aucune installation du module ni construction de
package n’est nécessaire. Les contrôles sont configurés pour éviter les caches
locaux lors des commandes ci-dessus.

L’API du futur service est décrite dans les [contrats](../contracts/).
Les poids et sorties audio restent hors du code et de Git.
