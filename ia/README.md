# ia — annotation et synthèse vocale

Le module reçoit du texte brut et renvoie des segments annotés, sans produire d’audio.
Le traitement reste dans l’architecture IA :

```text
ia/
├── src/
│   ├── main.py
│   ├── test_fonctionnel_annotator.py
│   └── lib/
│       ├── text/annotator/    # Découpage, règles et annotation
│       ├── api/llm.py        # API locale et préparation d’Ollama
│       ├── audio/            # Traitement audio à venir
│       └── quality/          # Contrôles qualité à venir
├── data/lexique_incises.json
├── tests/
└── temp/                     # Essais historiques conservés localement
```

## Démarrer avec Jan

Python 3.11 ou supérieur, dans Conda ou un venv classique. Le projet utilise
la bibliothèque standard et `python-dotenv` pour la configuration : aucun SDK
OpenAI, MLX ou PyTorch à installer dans le projet.

1. Dans Jan, sélectionner le modèle local **mlx-community/Qwen3-4B-4bit** côté MLX
   sur Mac Apple Silicon. [Référence exacte du modèle](https://huggingface.co/mlx-community/Qwen3-4B-4bit).
2. Dans Settings > Local API Server, sélectionner ce modèle et démarrer le serveur.
3. Utiliser le **seul `.env` situé à la racine du dépôt**, commun avec Django et la
   base de données. Le créer une fois depuis `.env.example` s’il n’existe pas,
   puis compléter `OPENAI_BASE_URL`, `OPENAI_API_KEY`, `OPENAI_MODEL` et, si nécessaire,
   `OPENAI_MAX_TOKENS` (budget total de réflexion et de réponse).
   Le modèle `.env.example` contient uniquement des valeurs fictives ; `.env`
   est ignoré par Git. Garder les paramètres déjà utilisés par les autres briques.
4. Installer la dépendance de configuration, puis lancer depuis `ia/` :

```bash
python -m pip install -r requirements.txt
python src/main.py source.txt --output segments.json
```

Les deux scripts IA chargent automatiquement ce `.env`, même lancés depuis un
autre dossier. Les options `--model` et `--base-url` sont prioritaires, puis les
variables déjà exportées dans le terminal, puis les valeurs du `.env`, puis les
défauts du code. `OPENAI_MODEL` sélectionne le modèle pour ces scripts ; un appel
Python direct peut le choisir explicitement avec `model=`.

L’adresse par défaut est `http://127.0.0.1:1337/v1`. Le client envoie le format
OpenAI `POST /chat/completions`. Aucun autre moteur n’est installé ni lancé pour
cette configuration. Jan gère le chargement du modèle et son accélération ; le
projet ne gère plus d’environnement Python dédié au LLM.

Pour Jan local, le nom logique `mlx-community/Qwen3-4B-4bit` est traduit en
`Qwen3-4B-4bit`, l’identifiant exposé par ton serveur. Si cet identifiant diffère,
utiliser `--model IDENTIFIANT_DANS_JAN`. `--base-url` ou `OPENAI_BASE_URL` permettent
de choisir une autre adresse. Le raisonnement du modèle est autorisé. Si Jan renvoie
un bloc `<think>…</think>` au début du contenu, le client sépare ce bloc **uniquement
s’il est complet**, puis transmet la réponse finale au validateur JSON inchangé.
Si la réflexion est déjà dans un champ séparé de l’API, seul `content` est utilisé.

`OPENAI_MAX_TOKENS=4096` dans le `.env` règle le budget de sortie total, réflexion
incluse. Une réflexion coupée, une fin par limite de tokens ou l’absence de réponse
finale provoquent une erreur : augmenter le budget si nécessaire. Aucun JSON n’est
extrait d’un texte arbitraire, aucune clôture ni correction n’est inventée. Les
messages système et utilisateur restent inchangés. Le raisonnement peut aider,
mais sa présence ne valide pas à elle seule la qualité des émotions.

Documentation : [serveur Jan](https://docs.jan.ai/desktop/api-server) et
[moteur MLX de Jan](https://docs.jan.ai/desktop/local-engine/mlx).
MLX est réservé aux Mac Apple Silicon ; le même format d’API peut être utilisé
avec un modèle GGUF servi par llama.cpp sur les autres postes.

## Option Ollama pour les autres postes

Pour choisir explicitement Ollama local :

```bash
python src/main.py source.txt --base-url http://127.0.0.1:11434/v1
```

À cette adresse uniquement, le script réutilise Ollama s’il tourne déjà. Sinon,
il le trouve ou lance son installateur officiel Windows, Linux ou macOS, puis
démarre le serveur sur le poste local. Le Qwen3 4B est téléchargé une fois s’il
manque. Internet et plusieurs Go de disque sont nécessaires ; le système peut
demander des droits d’installation. Cela ne s’exécute jamais avec Jan par défaut.

Ollama choisit son accélération selon le matériel et les pilotes disponibles :
CPU, GPU compatible ou Metal sur Mac. Toutes les cartes ne sont pas prises en
charge : voir les [matériels pris en charge](https://docs.ollama.com/gpu).

Le modèle logique par défaut reste `mlx-community/Qwen3-4B-4bit`. Pour Ollama local,
le client traduit cet identifiant en `qwen3:4b` (Qwen3 4B, GGUF Q4_K_M). Les poids
GGUF diffèrent des poids MLX : la qualité émotionnelle et les temps doivent être
comparés. Le rapport distingue `modele` et `modele_api`. La réflexion est autorisée
sur Ollama via `reasoning_effort="medium"`. Le serveur gère désormais la mémoire du
modèle ; la fin de l’annotation ne signifie pas l’arrêt du serveur.

## Appel réutilisable

Depuis `src/main.py` :

```python
from lib.text.annotator import annotate_text

segments = annotate_text("« Reviens ! hurla-t-il. »", strip_incises=False)
```

Depuis un script dans `ia/`, utiliser `from src.lib.text.annotator import annotate_text`.
Les paramètres `model=`, `base_url=` et `api_key=` configurent le serveur.
`python=` et `batch_size=` liés à l’ancien worker MLX sont retirés.

Chaque segment possède exactement `id` (entier positif consécutif), `type`
(`narration`, `dialogue`, `incise`), `text` (chaîne) et `emotion` (preset).
Les neuf presets exposés par `PRESETS` sont : `neutre`, `colere`, `chuchotement`,
`tristesse`, `joie`, `peur`, `tension`, `ironie`, `hurle`.
La sortie finale ne contient pas `NEED_LLM`. Un texte vide donne `[]`.

`strip_incises=False` conserve les incises neutres. `True` applique le retrait après
résolution, réunit les répliques compatibles et renumérote. Les compléments d’action
non reconnus restent intégralement en narration neutre. Parseur, lexique, prompts,
validation des réponses et reprise unique restent inchangés.

`resolver=` permet toujours d’injecter un autre moteur, qui doit résoudre uniquement
`NEED_LLM`, sans modifier les IDs, types, textes ou émotions établies. Les erreurs
réseau ou HTTP remontent à l’appelant ; elles ne deviennent pas du texte neutre.
Seules les réponses textuelles du modèle refusées après reprise suivent le repli
neutre existant, avec rejet journalisé.

## Vérifier

```bash
python src/test_fonctionnel_annotator.py
python -m unittest discover -s tests -p 'test_*.py'
python -m pytest
ruff check --no-cache .
ruff format --no-cache --check .
```

Le test fonctionnel affiche les résultats réels des deux formats et refuse tout
repli neutre après rejet du modèle ; les mêmes
options `--base-url` et `--model` sont disponibles pour Jan ou un autre serveur.
Les 46 tests métier restent présents. Les tests supplémentaires vérifient le
protocole HTTP, les erreurs, les reprises et la préparation d’Ollama. Ils utilisent
un serveur HTTP de test et des installateurs simulés, sans téléchargement réel.
Les essais de `temp/` restent hors de cette suite.

Installation officielle : [Ollama](https://ollama.com/download).
Le futur service TTS communique avec le web via les [contrats](../contracts/).

## Évaluation des faiblesses connues

```bash
python src/test_fonctionnel_annotator.py --evaluation
```

Cette commande reprend la scène synthétique historique, sans en réécrire le texte.
Elle contrôle sept critères : clés et chauffeur neutres, sous-texte de trahison,
départ sans cri, murmure, joie et cri explicites. Une erreur, une cible absente ou
un repli neutre font échouer la commande. `--report chemin/rapport.json` conserve
les contrôles, les annotations et le diagnostic du moteur pour une comparaison
avant/après, sans clé API. La fixture est dans `tests/fixtures/sous_texte.json`.

Ces critères sont des garde-fous ciblés ; ils ne prouvent pas la qualité de
l’annotation sur tous les romans. Les tests unitaires simulent les réponses du
LLM ; il faut aussi relancer cette évaluation réelle après un changement de
modèle, de prompt ou de moteur. Les attendus ne doivent pas être ajustés pour
faire disparaître un échec.
