"""Sépare narration, répliques et incises sans retirer de mots prononcés."""

import argparse
import json
import re
from pathlib import Path

from .lexicon import APRES, AVANT, INTERNE, emotion_incise
from .types import Segment

BALISES = re.compile(r"«|»|(?m:^[ \t]*—)|\r?\n[ \t]*\r?\n")
PONCTUATION = re.compile(r"[,.!?…]")


def decouper_brut(texte: str) -> list[tuple[str, str]]:
    """Découpe les blocs selon les guillemets, tirets et paragraphes."""
    morceaux, debut, profondeur, tiret, mode = [], 0, 0, False, "narration"
    for balise in BALISES.finditer(texte):
        valeur, a, b = balise[0], balise.start(), balise.end()
        if valeur == "«":
            if profondeur == 0 and not tiret:
                morceaux.append((mode, texte[debut:a]))
                debut, mode = a, "dialogue"
            profondeur += 1
        elif valeur == "»" and profondeur:
            profondeur -= 1
            if profondeur == 0 and not tiret:
                morceaux.append((mode, texte[debut:b]))
                debut, mode = b, "narration"
        elif profondeur == 0:
            morceaux.append((mode, texte[debut:a]))
            debut, tiret = a, valeur.lstrip().startswith("—")
            mode = "dialogue" if tiret else "narration"
    morceaux.append((mode, texte[debut:]))
    return morceaux


def fin_incise(texte: str, debut_tete: int) -> int:
    """Renvoie la position suivant la ponctuation finale de l'incise."""
    fin = PONCTUATION.search(texte, debut_tete)
    return fin.end() if fin else len(texte)


def separer_dialogue(texte: str) -> list[tuple[str, str]]:
    """Sépare les répliques et leurs incises internes sans réécrire les mots."""
    debut, morceaux = 0, []
    for match in INTERNE.finditer(texte.replace("’", "'")):
        if match.start("tete") < debut:
            continue
        fin = fin_incise(texte, match.end("tete"))
        morceaux.extend(
            [
                ("dialogue", texte[debut : match.start("tete")]),
                ("incise", texte[match.start("tete") : fin]),
            ]
        )
        debut = fin
    morceaux.append(("dialogue", texte[debut:]))
    return morceaux


def separer_narration(
    texte: str, apres_dialogue: bool, avant_dialogue: bool
) -> list[tuple[str, str]]:
    """Isole les incises immédiatement avant ou après une réplique."""
    morceaux = []
    if apres_dialogue and (match := APRES.match(texte.replace("’", "'"))):
        fin = fin_incise(texte, match.end("tete"))
        morceaux.append(("incise", texte[match.start("tete") : fin]))
        texte = texte[fin:]
    if avant_dialogue and texte.rstrip().endswith(":"):
        frontieres = list(re.finditer(r"[.!?;]\s+|,\s*|\n\s*\n", texte))
        debut = frontieres[-1].end() if frontieres else 0
        if AVANT.match(texte[debut:].replace("’", "'")):
            morceaux.extend([("narration", texte[:debut]), ("incise", texte[debut:])])
            return morceaux
    morceaux.append(("narration", texte))
    return morceaux


def parse(text: str) -> list[Segment]:
    """Découpe le texte en segments avec IDs ; les dialogues ambigus portent NEED_LLM.

    Raises:
        TypeError: Si text ne contient pas une chaîne de caractères."""
    if not isinstance(text, str):
        raise TypeError("text doit être une chaîne")
    morceaux = []
    bruts = decouper_brut(text)
    for index, (typ, contenu) in enumerate(bruts):
        if typ == "dialogue":
            contenu = re.sub(r"^\s*—\s*", "", contenu).strip(" \r\n\t«»")
            morceaux.extend(separer_dialogue(contenu))
        else:
            precedent = next((t for t, c in reversed(morceaux) if c.strip()), None)
            suivant = next((t for t, c in bruts[index + 1 :] if c.strip()), None)
            morceaux.extend(
                separer_narration(contenu, precedent == "dialogue", suivant == "dialogue")
            )
    segments = [
        {
            "id": i,
            "type": typ,
            "text": contenu.strip(),
            "emotion": "NEED_LLM" if typ == "dialogue" else "neutre",
        }
        for i, (typ, contenu) in enumerate(((t, c) for t, c in morceaux if c.strip()), 1)
    ]
    indices = {}
    for i, segment in enumerate(segments):
        if segment["type"] != "incise":
            continue
        fin = segment["text"][-1]
        voisins = [i + 1] if fin == ":" else [i - 1, i + 1] if fin == "," else [i - 1]
        for j in voisins:
            if 0 <= j < len(segments) and segments[j]["type"] == "dialogue":
                indices.setdefault(j, []).append(emotion_incise(segment["text"]))
    for i, emotions in indices.items():
        segments[i]["emotion"] = emotions[0] if len(set(emotions)) == 1 else "NEED_LLM"
    return segments


def main() -> None:
    """Écrit les segments pré-LLM dans un fichier JSON."""
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("--output", type=Path, default=Path("segments.json"))
    args = cli.parse_args()
    if args.source.resolve() == args.output.resolve():
        cli.error("La sortie doit être différente du texte source.")
    segments = parse(args.source.read_text(encoding="utf-8"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporaire = args.output.with_name(args.output.name + ".tmp")
    temporaire.write_text(json.dumps(segments, ensure_ascii=False, indent=2) + "\n")
    temporaire.replace(args.output)
    print(
        f"{len(segments)} segments ; {sum(s['emotion'] == 'NEED_LLM' for s in segments)} à annoter."
    )
