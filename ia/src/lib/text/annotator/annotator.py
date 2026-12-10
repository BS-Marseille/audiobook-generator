"""Annotation du texte par une API LLM locale, avec validation stricte du JSON."""

import copy
import json
import sys
import time
from collections.abc import Callable, Collection
from typing import Any

from ...api.llm import adresse_api, completion, modele_api, preparer_ollama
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


def annotate_segments(
    segments: list[Segment],
    *,
    model: str = DEFAULT_MODEL,
    base_url: str | None = None,
    api_key: str | None = None,
    scene_words: int = 1000,
    timeout: int = 1200,
) -> tuple[list[Segment], dict[str, Any], dict[str, Any]]:
    """Résout les dialogues via une API locale compatible OpenAI.

    Renvoie (segments, diff, rapport), sans retirer les incises. Ollama est
    préparé uniquement si son URL locale est explicitement choisie. Jan, par
    défaut, doit déjà fonctionner. Une erreur réseau remonte ; un JSON du modèle invalide
    garde la reprise unique et le repli neutre existants.
    """
    if not 1 <= timeout <= 1200:
        raise ValueError("timeout : 1–1200 secondes")
    original = copy.deepcopy(segments)
    scenes = construire_scenes(original, scene_words)
    base_url = adresse_api(base_url)
    modele = modele_api(model, base_url)
    reponses, rejets = [], []
    if scenes:
        preparer_ollama(modele, base_url, api_key)
    debut = time.monotonic()
    for scene in scenes:
        limite = max(2048, min(8192, 96 * len(scene["ids"]) + 1024))

        def generer(messages: list[dict[str, str]], limite: int = limite) -> str:
            restant = timeout - (time.monotonic() - debut)
            if restant <= 0:
                raise TimeoutError("Délai d'annotation LLM dépassé")
            return completion(
                messages,
                model=modele,
                base_url=base_url,
                api_key=api_key,
                max_tokens=limite,
                timeout=restant,
            )

        texte = generer(prompt(scene))
        try:
            texte = verifier_avec_reprise(scene, texte, generer)
        except ValueError as erreur:
            rejets.append({"ids": scene["ids"], "motif": str(erreur), "reponse": texte})
            print(f"Réponse rejetée : ids {scene['ids']} lus en neutre.", file=sys.stderr)
            texte = '{"annotations":[]}'
        reponses.append(texte)
    sortie, diff = appliquer(original, scenes, reponses, rejets)
    rapport = {
        "modele": model,
        "modele_api": modele,
        "base_url": base_url,
        "temperature": TEMPERATURE,
        "scenes": len(scenes),
        "resolus": sum(len(s["ids"]) for s in scenes),
        "non_neutres": len(diff["annotations"]),
        "secondes": round(time.monotonic() - debut, 3),
        "annotation_llm_terminee": True,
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
    model: str = DEFAULT_MODEL,
    base_url: str | None = None,
    api_key: str | None = None,
    scene_words: int = 1000,
    timeout: int = 1200,
) -> list[Segment]:
    """Annote un texte français et renvoie ses segments JSON prêts pour la lecture.

    Args:
        text: Texte brut ; les délimiteurs typographiques sont traités par parse.
        strip_incises: Retrait après résolution, désactivé par défaut. Les actions
            narratives sont conservées et les répliques compatibles sont réunies.
        resolver: Alternative au LLM ; reçoit une copie de tous les segments et
            résout uniquement NEED_LLM, sans modifier texte, types ni IDs.
        model: Identifiant du modèle ; le 4B par défaut correspond à qwen3:4b sur Ollama.
        base_url: URL OpenAI locale, ou OPENAI_BASE_URL ; Jan par défaut.
        api_key: Clé du serveur, ou OPENAI_API_KEY ; aucune clé cloud requise.
        scene_words: Budget de mots par scène, avec trois segments de contexte.
        timeout: Budget des requêtes LLM, entre 1 et 1200 secondes, hors installation.

    Returns:
        Liste de dicts id, type, text, emotion ; IDs consécutifs à partir de 1,
        émotions parmi PRESETS. Une chaîne vide donne une liste vide.

    Raises:
        TypeError: Si text n’est pas une chaîne ou strip_incises un booléen.
        ValueError: Si le contrat des segments, du resolver ou des scènes est violé.
        ConnectionError: Si le serveur choisi n'est pas accessible.
        RuntimeError: Si le serveur renvoie une erreur HTTP ou un format inexploitable.
        TimeoutError: Si les requêtes LLM dépassent timeout.
    """
    if type(strip_incises) is not bool:
        raise TypeError("strip_incises doit être un booléen")
    segments = parse(text)
    if any(s["emotion"] == "NEED_LLM" for s in segments):
        if resolver is None:
            resultat, _, _ = annotate_segments(
                segments,
                model=model,
                base_url=base_url,
                api_key=api_key,
                scene_words=scene_words,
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
