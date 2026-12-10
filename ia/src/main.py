"""Point d’entrée de la partie IA pour l’annotation du texte."""

import argparse
import json
import os
from pathlib import Path

if __package__:
    from .lib.api.llm import charger_configuration
    from .lib.text.annotator import DEFAULT_MODEL, annotate_text
else:
    from lib.api.llm import charger_configuration
    from lib.text.annotator import DEFAULT_MODEL, annotate_text

__all__ = ["annotate_text", "main"]


def main() -> None:
    """Annote un fichier texte et écrit les segments JSON."""
    charger_configuration()
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("--output", type=Path, default=Path("segments_annotated.json"))
    cli.add_argument("--strip-incises", action="store_true", help="Retrait après annotation LLM")
    cli.add_argument("--base-url", help="API locale OpenAI ; Jan par défaut, Ollama possible")
    cli.add_argument("--model", default=os.environ.get("OPENAI_MODEL") or DEFAULT_MODEL)
    cli.add_argument("--scene-words", type=int, default=1000)
    cli.add_argument("--timeout", type=int, default=1200)
    args = cli.parse_args()
    if args.source.resolve() == args.output.resolve():
        cli.error("La sortie doit être différente du texte source.")
    segments = annotate_text(
        args.source.read_text(encoding="utf-8"),
        strip_incises=args.strip_incises,
        base_url=args.base_url,
        model=args.model,
        scene_words=args.scene_words,
        timeout=args.timeout,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporaire = args.output.with_name(args.output.name + ".tmp")
    temporaire.write_text(json.dumps(segments, ensure_ascii=False, indent=2) + "\n")
    temporaire.replace(args.output)
    args.output.with_name("annotation_rapport.json").write_text(
        json.dumps(
            {
                "annotation_llm_terminee": True,
                "strip_incises": args.strip_incises,
                "sortie": str(args.output),
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n"
    )
    print(f"{len(segments)} segments ; strip_incises={args.strip_incises}.")


if __name__ == "__main__":
    main()
