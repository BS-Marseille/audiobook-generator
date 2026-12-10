"""Lexique plat ; aucun classement hors de l'incise immédiate."""

import json
import re
from collections.abc import Iterable
from pathlib import Path

PRESETS = frozenset(
    {"neutre", "colere", "chuchotement", "tristesse", "joie", "peur", "tension", "ironie", "hurle"}
)
LEXIQUE = json.loads(
    (Path(__file__).resolve().parents[4] / "data" / "lexique_incises.json").read_text()
)
NEGATION = re.compile(r"\b(?:ne|pas|sans|guère|nullement|jamais|non)\b|\bn'", re.I)
INVERSION = re.compile(r"(?:-t)?-(?:ils|elles|il|elle|je|tu|nous|vous)\b", re.I)
MOTS = re.compile(r"\w+(?:['’-]\w+)*")


def normaliser(texte: str) -> str:
    """Normalise les espaces, la casse et les apostrophes de l'incise."""
    return " ".join(texte.lower().replace("’", "'").split())


def alternatives(expressions: Iterable[str]) -> str:
    """Construit les alternatives regex des expressions, des plus longues aux plus courtes."""
    return "|".join(
        re.escape(s).replace(r"\ ", r"\s+") for s in sorted(expressions, key=len, reverse=True)
    )


def motif(expressions: Iterable[str]) -> re.Pattern[str]:
    """Compile une expression du lexique avec ses frontières de mots."""
    return re.compile(rf"(?<![\w'])({alternatives(expressions)})(?![\w'])", re.I)


FORTS = {emotion: motif(formes) for emotion, formes in LEXIQUE["verbes_forts"].items()}
MODIFICATEURS = {emotion: motif(formes) for emotion, formes in LEXIQUE["modificateurs"].items()}
DECLENCHEUR = motif(LEXIQUE["verbes_declencheurs"])
FORMES = set(LEXIQUE["verbes_declencheurs"])
FORMES.update(f for formes in LEXIQUE["verbes_forts"].values() for f in formes)
VERBE = rf"(?:{alternatives(FORMES)})"
PRONOM = r"(?:ils|elles|il|elle|je|tu|nous|vous|on)"
TETE = rf"(?:(?:ne\s+|n')?{VERBE}(?:-t)?-{PRONOM})(?!\w)"
SUJET = rf"(?:{PRONOM}|[A-ZÀÂÇÉÈÊËÎÏÔÙÛÜŒ][\w'-]*(?:\s+[A-ZÀÂÇÉÈÊËÎÏÔÙÛÜŒ][\w'-]*)?)"
AVANT = re.compile(rf"^\s*(?:(?:{SUJET})\s+)?(?:ne\s+|n')?{VERBE}\b", re.I)
APRES = re.compile(rf"^\s*,?\s*(?P<tete>{TETE})", re.I)
INTERNE = re.compile(rf"(?<=[,!?:…])\s*(?P<tete>{TETE})", re.I)


def emotion_incise(texte: str) -> str:
    """Abstention si négation, plus de 12 mots ou indices contradictoires."""
    texte = normaliser(texte)
    if len(MOTS.findall(texte)) > 12 or NEGATION.search(texte):
        return "NEED_LLM"
    texte = INVERSION.sub("", texte)
    valeurs = {emotion for emotion, regex in FORTS.items() if regex.search(texte)}
    if DECLENCHEUR.search(texte):
        valeurs.update(emotion for emotion, regex in MODIFICATEURS.items() if regex.search(texte))
    return next(iter(valeurs)) if len(valeurs) == 1 else "NEED_LLM"


PROSODIE = re.compile(
    rf"(?:{alternatives({f for fs in LEXIQUE['modificateurs'].values() for f in fs})}"
    r"|sans joie|presque|à peine|un peu|très|tout|ne|pas|sans|guère|nullement"
    r"|jamais|du tout|et)(?!\w)"
)


def incise_supprimable(texte: str) -> bool:
    """N'efface que les incises entièrement reconnues ; tout résidu est conservé."""
    texte = normaliser(texte)
    if len(MOTS.findall(texte)) > 12:
        return False
    tete = APRES.match(texte) or AVANT.match(texte)
    if not tete:
        return False
    reste = texte[tete.end() :].strip(" ,.;:!?…")
    while reste:
        modificateur = PROSODIE.match(reste)
        if not modificateur:
            return False
        reste = reste[modificateur.end() :].strip(" ,.;:!?…")
    return True
