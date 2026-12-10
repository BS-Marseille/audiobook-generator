"""Vérification réelle du pipeline avec le modèle 4B, sans synthèse audio."""

import argparse
import json
import os

if __package__:
    from .lib.api.llm import adresse_api, charger_configuration
    from .lib.text.annotator import DEFAULT_MODEL, PRESETS, Segment, annotate_text, parse
else:
    from lib.api.llm import adresse_api, charger_configuration
    from lib.text.annotator import DEFAULT_MODEL, PRESETS, Segment, annotate_text, parse

TEXTE = """La porte grinça.
« Reviens ! hurla-t-il. »
« Non, souffla-t-elle, pas ce soir. »
« Tu as reçu ma lettre ? »
Elle attendit.
"""

ROMAN = [
    ("narration", "La porte grinça.", "neutre"),
    ("dialogue", "Reviens !", "hurle"),
    ("incise", "hurla-t-il.", "neutre"),
    ("dialogue", "Non,", "chuchotement"),
    ("incise", "souffla-t-elle,", "neutre"),
    ("dialogue", "pas ce soir.", "chuchotement"),
    ("dialogue", "Tu as reçu ma lettre ?", None),
    ("narration", "Elle attendit.", "neutre"),
]
DRAMATISATION = [
    ("narration", "La porte grinça.", "neutre"),
    ("dialogue", "Reviens !", "hurle"),
    ("dialogue", "Non, pas ce soir.", "chuchotement"),
    ("dialogue", "Tu as reçu ma lettre ?", None),
    ("narration", "Elle attendit.", "neutre"),
]


def verifier(segments: list[Segment], attendus: list[tuple[str, str, str | None]]) -> None:
    """Vérifie le schéma, les textes, les IDs et les émotions explicites."""
    if len(segments) != len(attendus):
        raise AssertionError(f"{len(attendus)} segments attendus, {len(segments)} reçus")
    for identifiant, (segment, attendu) in enumerate(zip(segments, attendus, strict=True), 1):
        typ, texte, emotion = attendu
        if set(segment) != {"id", "type", "text", "emotion"}:
            raise AssertionError(f"Champs invalides : {segment}")
        if (segment["id"], segment["type"], segment["text"]) != (identifiant, typ, texte):
            raise AssertionError(f"Segment {identifiant} inattendu : {segment}")
        if segment["emotion"] not in PRESETS:
            raise AssertionError(f"Émotion non résolue ou invalide : {segment}")
        if emotion is not None and segment["emotion"] != emotion:
            raise AssertionError(f"Émotion explicite {emotion!r} attendue : {segment}")


def main() -> None:
    """Exécute les deux formats avec le vrai LLM et affiche leurs segments JSON."""
    charger_configuration()
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--base-url", help="API locale OpenAI ; Jan par défaut, Ollama possible")
    cli.add_argument("--model", default=os.environ.get("OPENAI_MODEL") or DEFAULT_MODEL)
    args = cli.parse_args()
    if not any(s["emotion"] == "NEED_LLM" for s in parse(TEXTE)):
        raise AssertionError("Le texte fonctionnel doit exercer la résolution LLM")
    base_url = adresse_api(args.base_url)
    print(f"Modèle : {args.model}\nAPI : {base_url}\n\n{TEXTE}", flush=True)
    for nom, retrait, attendus in [("Roman", False, ROMAN), ("Dramatisation", True, DRAMATISATION)]:
        print(f"\n{nom} — strip_incises={retrait}", flush=True)
        segments = annotate_text(TEXTE, strip_incises=retrait, model=args.model, base_url=base_url)
        print(json.dumps(segments, ensure_ascii=False, indent=2), flush=True)
        verifier(segments, attendus)
    print("\nTest fonctionnel réussi : deux formats, schéma et émotions explicites vérifiés.")


if __name__ == "__main__":
    main()
