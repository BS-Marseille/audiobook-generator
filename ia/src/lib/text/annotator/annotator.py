"""Étape 2 : annotations JSON diff, puis arrêt du processus MLX avant sauvegarde."""

import argparse
import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Collection
from pathlib import Path
from typing import Any

from .lexicon import PRESETS
from .types import Segment

TEMPERATURE = 0.0
DEFAULT_MODEL = "mlx-community/Qwen3-4B-4bit"
SYSTEM_PROMPT = """Tu es un ingénieur voix pour livre audio français. Ton objectif est une lecture naturelle, fluide et sobre — JAMAIS théâtrale ni surjouée.

Règles strictes :
1. N'annote QUE les IDs portant la balise `A_ANNOTER`. Ignore les lignes `contexte` et `deja_tague`.
2. Règle d'or de sobriété : 75 % des répliques d'un roman sont `neutre` (conversation normale, lecture d'une lettre/carte, question simple, léger agacement, explication). Si la réplique n'a pas une charge émotionnelle FORTE et incontestable, OMETS son ID du JSON.
3. Avant `"emotion"`, identifie d'abord `"locuteur"` (qui parle) puis `"indice"` (le fait précis du contexte qui justifie une émotion forte pour CE locuteur précis).
4. Choisis `"emotion"` uniquement parmi : `colere`, `chuchotement`, `tristesse`, `joie`, `peur`, `tension`, `ironie`, `hurle`.
5. Seuils de déclenchement (échelle décalée vers la retenue) :
  - `colere` : uniquement fureur ouverte ou confrontation violente (PAS pour du simple dépit, de l'impatience ou une phrase sèche).
  - `tension` : uniquement menace, danger immédiat ou secret lourd (PAS pour lire un document ou poser une question).
  - `tristesse` : uniquement chagrin profond, abattement ou deuil (PAS pour une simple explication).
  - `hurle` : uniquement cri explicite.
  - `chuchotement` : uniquement voix basse ou discrétion explicite.

Réponds uniquement en JSON :
{"annotations": [{"id": 0, "locuteur": "nom", "indice": "fait précis du contexte", "emotion": "preset_valide"}]}
"""  # noqa: E501


def sans_doublons(paires: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reconstruit un objet JSON et refuse les clés dupliquées avec ValueError."""
    objet = {}
    for cle, valeur in paires:
        if cle in objet:
            raise ValueError(f"Clé JSON dupliquée : {cle}")
        objet[cle] = valeur
    return objet


def lire_json(texte: str) -> Any:
    """Décode un JSON strict ; lève ValueError si le JSON ou ses clés sont invalides."""
    return json.loads(texte, object_pairs_hook=sans_doublons)


def verifier_segments(segments: list[Segment]) -> None:
    """Valide le schéma et les émotions ; lève ValueError si le contrat est violé."""
    if not isinstance(segments, list):
        raise ValueError("segments.json doit contenir une liste")
    ids = set()
    for s in segments:
        obligatoires = {"id", "type", "text", "emotion"}
        if not isinstance(s, dict) or not obligatoires <= set(s) or set(s) - obligatoires:
            raise ValueError("Champs attendus : id, type, text, emotion")
        if type(s["id"]) is not int or s["id"] < 1 or s["id"] in ids:
            raise ValueError("Chaque id doit être un entier positif unique")
        ids.add(s["id"])
        if s["type"] not in {"narration", "dialogue", "incise"} or not isinstance(s["text"], str):
            raise ValueError("Type de segment ou texte invalide")
        if not isinstance(s["emotion"], str) or s["emotion"] not in PRESETS | {"NEED_LLM"}:
            raise ValueError("Preset invalide")
        if s["type"] == "incise" and s["emotion"] != "neutre":
            raise ValueError("Une incise doit rester neutre")
        if s["emotion"] == "NEED_LLM" and s["type"] != "dialogue":
            raise ValueError("Seul un dialogue peut demander une annotation")


def construire_scenes(segments: list[Segment], mots: int = 1000) -> list[dict[str, Any]]:
    """Blocs consécutifs complets, précédés des 3 derniers segments du bloc précédent."""
    if mots < 1:
        raise ValueError("Budgets de mots invalides")
    verifier_segments(segments)
    groupes, debut, taille = [], 0, 0
    for i, s in enumerate(segments):
        n = len(s["text"].split())
        if n > mots:
            raise ValueError(f"Segment {s['id']} trop long : le découper en amont")
        if taille + n > mots:
            groupes.append((debut, i))
            debut, taille = i, 0
        taille += n
    if debut < len(segments):
        groupes.append((debut, len(segments)))
    scenes, precedent = [], []
    for a, b in groupes:
        ids = [s["id"] for s in segments[a:b] if s["emotion"] == "NEED_LLM"]
        overlap, precedent = precedent[-3:], segments[a:b]
        if not ids:
            continue
        scenes.append({"ids": ids, "segments": segments[a:b], "context": overlap})
    return scenes


def schema_diff(ids: Collection[int]) -> dict[str, Any]:
    """Construit le schéma JSON des annotations pour les seuls IDs autorisés."""
    annotations = {
        "type": "array",
        "maxItems": len(ids),
        "uniqueItems": True,
        "items": {
            "type": "object",
            "additionalProperties": False,
            "required": ["id", "locuteur", "indice", "emotion"],
            "properties": {
                "id": {"type": "integer", "enum": ids},
                "locuteur": {"type": "string", "minLength": 1},
                "indice": {"type": "string", "minLength": 1},
                "emotion": {"type": "string", "enum": sorted(PRESETS - {"neutre"})},
            },
        },
    }
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["annotations"],
        "properties": {"annotations": annotations},
    }


def valider_diff(reponse: str, ids: Collection[int]) -> list[dict[str, Any]]:
    """Valide une réponse JSON et renvoie ses annotations ; lève ValueError si invalide."""
    enveloppe = lire_json(reponse)
    if not isinstance(enveloppe, dict) or set(enveloppe) != {"annotations"}:
        raise ValueError("Le modèle doit répondre par un objet contenant uniquement annotations")
    lignes = enveloppe["annotations"]
    if not isinstance(lignes, list):
        raise ValueError("annotations doit contenir une liste")
    vus, retenues = set(), []
    for ligne in lignes:
        if (
            not isinstance(ligne, dict)
            or not {"id", "emotion"} <= set(ligne)
            or set(ligne) - {"id", "locuteur", "indice", "emotion"}
        ):
            raise ValueError("Réponse refusée : id, locuteur, indice et emotion seulement")
        identifiant, emotion = ligne["id"], ligne["emotion"]
        if type(identifiant) is not int or identifiant not in ids or identifiant in vus:
            raise ValueError("Réponse refusée : id inconnu, protégé ou dupliqué")
        vus.add(identifiant)
        if emotion is None or emotion == "neutre":
            continue
        if not isinstance(ligne.get("locuteur"), str) or not ligne["locuteur"].strip():
            raise ValueError(f"ID {identifiant} : locuteur non vide attendu")
        if not isinstance(ligne.get("indice"), str) or not ligne["indice"].strip():
            raise ValueError(f"ID {identifiant} : indice de diagnostic non vide attendu")
        if not isinstance(emotion, str) or emotion not in PRESETS - {"neutre"}:
            raise ValueError(
                f"ID {identifiant} : emotion {emotion!r} interdite ; "
                "omettre les annotations neutres"
            )
        retenues.append(ligne)
    return retenues


def appliquer(
    segments: list[Segment],
    scenes: list[dict[str, Any]],
    reponses: list[str],
    rejets: list[dict[str, Any]] | None = None,
) -> tuple[list[Segment], dict[str, Any]]:
    """Résout les dialogues sur une copie ; journalise les réponses rejetées en neutre."""
    verifier_segments(segments)
    if len(scenes) != len(reponses):
        raise ValueError("Il manque une réponse de scène")
    attendus = {s["id"] for s in segments if s["emotion"] == "NEED_LLM"}
    possedes = [identifiant for scene in scenes for identifiant in scene["ids"]]
    if set(possedes) != attendus or len(possedes) != len(attendus):
        raise ValueError("Les scènes doivent couvrir chaque id à annoter une seule fois")
    diff = []
    for scene, reponse in zip(scenes, reponses, strict=True):
        try:
            diff.extend(valider_diff(reponse, set(scene["ids"])))
        except ValueError as erreur:
            if rejets is not None:
                rejets.append({"ids": scene["ids"], "motif": str(erreur), "reponse": reponse})
    annotations = {ligne["id"]: ligne for ligne in diff}
    sortie = copy.deepcopy(segments)
    for segment in sortie:
        if segment["id"] in attendus:
            annotation = annotations.get(segment["id"], {})
            segment["emotion"] = annotation.get("emotion", "neutre")
    return sortie, {"annotations": sorted(diff, key=lambda ligne: ligne["id"])}


def formater_scene(scene: dict[str, Any]) -> str:
    """Formate les segments de la scène en distinguant cibles et contexte."""
    lignes = []
    for contexte, segments in ((True, scene["context"]), (False, scene["segments"])):
        for s in segments:
            if contexte or s["type"] in {"narration", "incise"}:
                role = "contexte"
            elif s["id"] in scene["ids"]:
                role = "A_ANNOTER"
            else:
                role = f"deja_tague:{s['emotion']}"
            texte = " ".join(s["text"].split())
            lignes.append(f"[ID:{s['id']} | {s['type']} | {role}] {texte}")
    return "\n".join(lignes)


def prompt(scene: dict[str, Any]) -> list[dict[str, str]]:
    """Assemble les messages système et utilisateur avec le schéma des IDs autorisés."""
    contenu = (
        "IDs autorisés : "
        + json.dumps(scene["ids"])
        + "\n\nScène :\n"
        + formater_scene(scene)
        + "\nSchéma de réponse pour ce bloc :\n"
        + json.dumps(schema_diff(scene["ids"]), ensure_ascii=False)
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": contenu},
    ]


def verifier_avec_reprise(
    scene: dict[str, Any], reponse: str, regenerer: Callable[[list[dict[str, str]]], str]
) -> str:
    """Une seule nouvelle demande au modèle si le contrat JSON est invalide."""
    try:
        valider_diff(reponse, set(scene["ids"]))
        return reponse
    except ValueError as erreur:
        messages = prompt(scene) + [
            {"role": "assistant", "content": reponse},
            {
                "role": "user",
                "content": (
                    f"Erreur de validation JSON : {erreur}.\n" + prompt(scene)[1]["content"]
                ),
            },
        ]
    corrigee = regenerer(messages)
    try:
        valider_diff(corrigee, set(scene["ids"]))
    except ValueError as erreur:
        raise ValueError(f"Dernière réponse refusée : {corrigee} ; {erreur}") from erreur
    return corrigee


def worker(jobs: Path, destination: Path, model_id: str, batch_size: int) -> None:
    """Charge le modèle local dans le processus enfant et écrit ses réponses JSON."""
    # Ces imports et les poids restent exclusivement dans ce processus enfant.
    import mlx.core as mx
    from huggingface_hub import snapshot_download
    from mlx_lm import load
    from mlx_lm.generate import batch_generate
    from mlx_lm.sample_utils import make_sampler

    local = Path(model_id)
    if not local.is_dir():
        local = Path(
            snapshot_download(
                model_id,
                local_files_only=True,
                allow_patterns=["*.json", "*.safetensors", "*.model"],
            )
        )
    scenes = lire_json(jobs.read_text(encoding="utf-8"))
    model, tokenizer = load(str(local))
    reponses, rejets = [], []
    mx.random.seed(42)
    for a in range(0, len(scenes), batch_size):
        lot = scenes[a : a + batch_size]
        tokens = [
            tokenizer.apply_chat_template(
                prompt(s), tokenize=True, add_generation_prompt=True, enable_thinking=False
            )
            for s in lot
        ]
        limites = [max(256, min(4096, 96 * len(s["ids"]) + 64)) for s in lot]
        result = batch_generate(
            model, tokenizer, tokens, max_tokens=limites, sampler=make_sampler(temp=TEMPERATURE)
        )
        for scene, texte, limite in zip(lot, result.texts, limites, strict=True):

            def regenerer(messages: list[dict[str, str]], limite: int = limite) -> str:
                entree = tokenizer.apply_chat_template(
                    messages, tokenize=True, add_generation_prompt=True, enable_thinking=False
                )
                return batch_generate(
                    model,
                    tokenizer,
                    [entree],
                    max_tokens=limite,
                    sampler=make_sampler(temp=TEMPERATURE),
                ).texts[0]

            try:
                texte = verifier_avec_reprise(scene, texte, regenerer)
            except ValueError as erreur:
                rejets.append({"ids": scene["ids"], "motif": str(erreur), "reponse": texte})
                print(
                    f"Réponse rejetée : ids {scene['ids']} lus en neutre.",
                    file=sys.stderr,
                    flush=True,
                )
                texte = '{"annotations":[]}'
            reponses.append(texte)
        mx.clear_cache()
        print(f"Scènes annotées : {len(reponses)}/{len(scenes)}", flush=True)
    destination.write_text(
        json.dumps({"reponses": reponses, "rejets": rejets}, ensure_ascii=False), encoding="utf-8"
    )
    # Aucun serveur persistant : la fin du processus libère ses allocations GPU.


def sauver(chemin: Path, valeur: Any) -> None:
    """Sauvegarde un objet JSON par remplacement atomique du fichier destination."""
    fd, temporaire = tempfile.mkstemp(prefix=chemin.name + ".", dir=chemin.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as flux:
            json.dump(valeur, flux, ensure_ascii=False, indent=2)
            flux.write("\n")
        os.replace(temporaire, chemin)
    finally:
        if os.path.exists(temporaire):
            os.unlink(temporaire)


def annotate_segments(
    segments: list[Segment],
    *,
    python: str = sys.executable,
    model: str = DEFAULT_MODEL,
    batch_size: int = 1,
    scene_words: int = 1000,
    timeout: int = 1200,
) -> tuple[list[Segment], dict[str, Any], dict[str, Any]]:
    """Résout NEED_LLM sans retirer les incises ni réécrire le texte.

    Renvoie (segments, diff, rapport). Les émotions explicites sont conservées.
    Les réponses encore invalides après une reprise sont résolues en neutre
    et consignées dans le rapport. Aucun modèle n'est chargé sans cible LLM.
    python désigne l'interpréteur équipé de MLX ; model doit être en cache local.

    Raises:
        ValueError: Si les segments ou les paramètres de scène sont invalides.
        subprocess.CalledProcessError: Si le processus enfant échoue.
        subprocess.TimeoutExpired: Si le processus enfant dépasse timeout.
    """
    if not 1 <= timeout <= 1200 or batch_size < 1:
        raise ValueError("timeout : 1–1200 secondes ; batch_size : au moins 1")
    original = copy.deepcopy(segments)
    scenes = construire_scenes(original, scene_words)
    debut = time.monotonic()
    reponses, rejets = [], []
    if scenes:
        with tempfile.TemporaryDirectory(prefix="annotation-") as temporaire:
            jobs, resultat = Path(temporaire) / "jobs.json", Path(temporaire) / "reponses.json"
            jobs.write_text(json.dumps(scenes, ensure_ascii=False), encoding="utf-8")
            commande = [
                str(python),
                "-m",
                f"{Path(__file__).parent.name}.worker",
                "_worker",
                str(jobs),
                str(resultat),
                model,
                str(batch_size),
            ]
            environnement = dict(
                os.environ,
                HF_HUB_OFFLINE="1",
                HF_DATASETS_OFFLINE="1",
                PYTHONDONTWRITEBYTECODE="1",
            )
            environnement["PYTHONPATH"] = os.pathsep.join(
                filter(
                    None, [str(Path(__file__).resolve().parents[1]), os.environ.get("PYTHONPATH")]
                )
            )
            subprocess.run(commande, env=environnement, check=True, timeout=timeout)
            paquet = lire_json(resultat.read_text(encoding="utf-8"))
            reponses, rejets = paquet["reponses"], paquet["rejets"]
    sortie, diff = appliquer(original, scenes, reponses, rejets)
    rapport = {
        "modele": model,
        "temperature": TEMPERATURE,
        "scenes": len(scenes),
        "resolus": sum(len(s["ids"]) for s in scenes),
        "non_neutres": len(diff["annotations"]),
        "secondes": round(time.monotonic() - debut, 3),
        "processus_llm_termine": True,
        "rejets": rejets,
        "ids_repli_neutre": sorted({identifiant for r in rejets for identifiant in r["ids"]}),
    }
    return sortie, diff, rapport


def main() -> None:
    """Résout un fichier de segments et sauvegarde les annotations et leur rapport."""
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("segments", type=Path)
    cli.add_argument(
        "--output", type=Path, help="Défaut : segments_annotated.json à côté de la source"
    )
    cli.add_argument("--python", default=sys.executable, help="Python avec mlx-lm installé")
    cli.add_argument("--model", default=DEFAULT_MODEL)
    cli.add_argument("--batch-size", type=int, default=1)
    cli.add_argument("--scene-words", type=int, default=1000)
    cli.add_argument("--timeout", type=int, default=1200)
    cli.add_argument("--strip-incises", action="store_true", help="Retrait après annotation")
    args = cli.parse_args()
    destination = args.output or args.segments.with_name("segments_annotated.json")
    if destination.resolve() == args.segments.resolve():
        cli.error("La sortie annotée doit être différente de segments.json")
    if not 1 <= args.timeout <= 1200 or args.batch_size < 1:
        cli.error("timeout attendu : 1–1200 secondes ; batch-size : au moins 1")
    original = args.segments.read_bytes()
    sortie, diff, rapport = annotate_segments(
        lire_json(original.decode("utf-8")),
        python=args.python,
        model=args.model,
        batch_size=args.batch_size,
        scene_words=args.scene_words,
        timeout=args.timeout,
    )
    if args.segments.read_bytes() != original:
        raise RuntimeError("segments.json a changé pendant le calcul ; aucune mise à jour")
    from .pipeline import finaliser

    sortie = finaliser(sortie, strip_incises=args.strip_incises)
    rapport["strip_incises"] = args.strip_incises
    destination.parent.mkdir(parents=True, exist_ok=True)
    rapport.update(sortie=str(destination), sha256_source=hashlib.sha256(original).hexdigest())
    sauver(destination.with_name("annotation_diff.json"), diff)
    sauver(destination, sortie)
    sauver(destination.with_name("annotation_rapport.json"), rapport)
    print(
        f"{len(diff['annotations'])} annotations non neutres. "
        "Processus LLM terminé ; texte et ids conservés."
    )
