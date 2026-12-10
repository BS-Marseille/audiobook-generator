"""Contrat public : annotation complète, puis format choisi par l'appelant."""

import copy
import sys
from collections.abc import Callable

from .annotator import DEFAULT_MODEL, annotate_segments, verifier_segments
from .lexicon import incise_supprimable
from .segmenter import parse
from .types import Segment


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
