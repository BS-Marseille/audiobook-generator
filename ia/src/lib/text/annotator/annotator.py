"""Étape 2 : annotations JSON diff, puis arrêt du processus MLX avant sauvegarde."""

import copy
import json
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Collection
from pathlib import Path
from typing import Any

from .lexicon import PRESETS, incise_supprimable
from .segmenter import Segment, parse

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


def finaliser(segments: list[Segment], strip_incises: bool = False) -> list[Segment]:
    """Finalise sur une copie, retire les incises si demandé, puis renumérote.

    Raises:
        TypeError: Si strip_incises n’est pas un booléen.
        ValueError: Si le schéma, les émotions ou une fusion sont invalides.
    """
    if type(strip_incises) is not bool:
        raise TypeError("strip_incises doit être un booléen")
    verifier_segments(segments)
    if any(s["emotion"] == "NEED_LLM" for s in segments):
        raise ValueError("Les émotions doivent être résolues avant de retirer les incises")
    sortie, joindre = [], False
    for i, original in enumerate(segments):
        segment = copy.deepcopy(original)
        if (
            strip_incises
            and segment["type"] == "incise"
            and not incise_supprimable(segment["text"])
        ):
            segment["type"] = "narration"
        if strip_incises and segment["type"] == "incise":
            joindre = (
                segment["text"].rstrip().endswith(",")
                and bool(sortie)
                and sortie[-1]["type"] == "dialogue"
                and i + 1 < len(segments)
                and segments[i + 1]["type"] == "dialogue"
            )
            if not joindre and sortie and sortie[-1]["type"] == "dialogue":
                if sortie[-1]["text"].endswith(",") and segment["text"].endswith(
                    (".", "!", "?", "…")
                ):
                    sortie[-1]["text"] = sortie[-1]["text"][:-1] + segment["text"][-1]
            continue
        if joindre:
            if sortie[-1]["emotion"] != segment["emotion"]:
                raise ValueError("Deux moitiés d'une réplique ont des émotions incompatibles")
            sortie[-1]["text"] += " " + segment["text"]
            joindre = False
        else:
            sortie.append(segment)
    for identifiant, segment in enumerate(sortie, 1):
        segment["id"] = identifiant
    return sortie


def annotate_text(
    text: str,
    strip_incises: bool = False,
    *,
    resolver: Callable[[list[Segment]], list[Segment]] | None = None,
    python: str = sys.executable,
    model: str = DEFAULT_MODEL,
    scene_words: int = 1000,
    batch_size: int = 1,
    timeout: int = 1200,
) -> list[Segment]:
    """Annote un texte français et renvoie ses segments JSON prêts pour la lecture.

    Args:
        text: Texte brut ; les délimiteurs typographiques sont traités par parse.
        strip_incises: Retrait après résolution, désactivé par défaut. Les actions
            narratives sont conservées et les répliques compatibles sont réunies.
        resolver: Alternative au LLM ; reçoit une copie de tous les segments et
            résout uniquement NEED_LLM, sans modifier texte, types ni IDs.
        python: Interpréteur du processus enfant, avec mlx-lm installé.
        model: Identifiant du modèle en cache local, ou chemin vers ses poids.
        scene_words: Budget de mots par scène, avec trois segments de contexte.
        batch_size: Nombre de scènes par lot LLM, au moins 1.
        timeout: Durée maximale du processus LLM, entre 1 et 1200 secondes.

    Returns:
        Liste de dicts id, type, text, emotion ; IDs consécutifs à partir de 1,
        émotions parmi PRESETS. Une chaîne vide donne une liste vide.

    Raises:
        TypeError: Si text n’est pas une chaîne ou strip_incises un booléen.
        ValueError: Si le contrat des segments, du resolver ou des scènes est violé.
        subprocess.CalledProcessError: Si le processus LLM échoue.
        subprocess.TimeoutExpired: Si le processus LLM dépasse timeout.
    """
    if type(strip_incises) is not bool:
        raise TypeError("strip_incises doit être un booléen")
    segments = parse(text)
    if any(s["emotion"] == "NEED_LLM" for s in segments):
        if resolver is None:
            resultat, _, _ = annotate_segments(
                segments,
                python=python,
                model=model,
                scene_words=scene_words,
                batch_size=batch_size,
                timeout=timeout,
            )
        else:
            resultat = resolver(copy.deepcopy(segments))
        verifier_segments(resultat)
        if [{k: s[k] for k in ("id", "type", "text")} for s in resultat] != [
            {k: s[k] for k in ("id", "type", "text")} for s in segments
        ]:
            raise ValueError("Le resolver ne doit changer ni le texte, ni les types, ni les IDs")
        if any(
            a["emotion"] != "NEED_LLM" and a["emotion"] != b["emotion"]
            for a, b in zip(segments, resultat, strict=True)
        ):
            raise ValueError("Le resolver ne doit pas modifier les émotions déjà établies")
        segments = resultat
    return finaliser(segments, strip_incises)
