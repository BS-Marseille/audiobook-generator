"""Types des segments, utilisables sans charger le moteur LLM."""

from typing import Literal, TypedDict

Emotion = Literal[
    "neutre", "colere", "chuchotement", "tristesse", "joie", "peur", "tension", "ironie", "hurle"
]
SegmentType = Literal["narration", "dialogue", "incise"]


class Segment(TypedDict):
    """Segment JSON ; NEED_LLM n'existe qu'avant la résolution des dialogues."""

    id: int
    type: SegmentType
    text: str
    emotion: Emotion | Literal["NEED_LLM"]
