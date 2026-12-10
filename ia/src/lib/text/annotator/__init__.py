"""Librairie d'annotation ; aucun chargement de modèle à l'import."""

from builtins import TypeError, ValueError

from .annotator import DEFAULT_MODEL, annotate_segments
from .lexicon import PRESETS
from .pipeline import annotate_text, finaliser
from .segmenter import parse
from .types import Emotion, Segment, SegmentType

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
