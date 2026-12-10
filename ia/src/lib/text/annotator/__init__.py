"""Librairie d'annotation ; aucun chargement de modèle à l'import."""

from builtins import TypeError, ValueError

from .annotator import DEFAULT_MODEL, annotate_segments, annotate_text, finaliser
from .lexicon import PRESETS
from .segmenter import Emotion, Segment, SegmentType, parse

__all__ = [
    "DEFAULT_MODEL",
    "PRESETS",
    "Emotion",
    "Segment",
    "SegmentType",
    "TypeError",
    "ValueError",
    "annotate_segments",
    "annotate_text",
    "finaliser",
    "parse",
]
