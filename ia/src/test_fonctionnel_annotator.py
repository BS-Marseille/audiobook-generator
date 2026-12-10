"""Vérification réelle du pipeline avec le modèle 4B, sans synthèse audio."""

import argparse
import json
import os
from pathlib import Path
from typing import Any

if __package__:
    from .lib.api.llm import adresse_api, charger_configuration
    from .lib.text.annotator import (
        DEFAULT_MODEL,
        PRESETS,
        Segment,
        annotate_segments,
        annotate_text,
        parse,
    )
else:
    from lib.api.llm import adresse_api, charger_configuration
    from lib.text.annotator import (
        DEFAULT_MODEL,
        PRESETS,
        Segment,
        annotate_segments,
        annotate_text,
        parse,
    )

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


def verifier_rapport(rapport: dict[str, Any]) -> None:
    """Refuse un succès apparent obtenu sans résolution ou grâce au repli neutre."""
    if not rapport.get("resolus"):
        raise AssertionError("Le test fonctionnel n'a pas exercé le LLM")
    if rapport.get("rejets") or rapport.get("ids_repli_neutre"):
        raise AssertionError("Réponse LLM rejetée : un repli neutre ne valide pas ce test")


def annoter(
    texte: str,
    retrait: bool,
    model: str,
    base_url: str,
) -> tuple[list[Segment], dict[str, Any]]:
    """Exerce l'API publique avec le vrai moteur et vérifie aussi son rapport."""
    rapport = {}

    def resoudre(segments: list[Segment]) -> list[Segment]:
        resultat, _, diagnostic = annotate_segments(segments, model=model, base_url=base_url)
        rapport.update(diagnostic)
        return resultat

    resultat = annotate_text(texte, strip_incises=retrait, resolver=resoudre)
    verifier_rapport(rapport)
    return resultat, rapport


def evaluer(model: str, base_url: str) -> dict[str, Any]:
    """Évalue les faiblesses connues sur la scène historique inchangée."""
    fichier = Path(__file__).resolve().parents[1] / "tests/fixtures/sous_texte.json"
    fixture = json.loads(fichier.read_text(encoding="utf-8"))
    segments, rapport = annoter(fixture["text"], False, model, base_url)
    controles = []
    for controle in fixture["controles"]:
        cibles = [
            s
            for s in segments
            if s["type"] == "dialogue" and s["text"].startswith(controle["prefixe"])
        ]
        if len(cibles) != 1:
            raise AssertionError(f"Cible du contrôle {controle['nom']} introuvable ou ambiguë")
        emotion = cibles[0]["emotion"]
        ok = emotion in controle["emotions"]
        controles.append({**controle, "obtenu": emotion, "ok": ok})
        print(f"{'OK' if ok else 'ÉCHEC'} — {controle['nom']} : {emotion}", flush=True)
    return {"controles": controles, "rapport": rapport, "segments": segments}


def main() -> None:
    """Exécute les deux formats avec le vrai LLM et affiche leurs segments JSON."""
    charger_configuration()
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--base-url", help="API locale OpenAI ; Jan par défaut, Ollama possible")
    cli.add_argument("--model", default=os.environ.get("OPENAI_MODEL") or DEFAULT_MODEL)
    cli.add_argument(
        "--evaluation", action="store_true", help="Évalue la scène historique de sous-texte"
    )
    cli.add_argument("--report", type=Path, help="Écrit les résultats JSON, sans clé API")
    args = cli.parse_args()
    if not any(s["emotion"] == "NEED_LLM" for s in parse(TEXTE)):
        raise AssertionError("Le texte fonctionnel doit exercer la résolution LLM")
    base_url = adresse_api(args.base_url)
    if args.evaluation:
        print(f"Évaluation de {args.model} sur la scène historique…", flush=True)
        resultat = evaluer(args.model, base_url)
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(json.dumps(resultat, ensure_ascii=False, indent=2) + "\n")
        echecs = sum(not c["ok"] for c in resultat["controles"])
        total = len(resultat["controles"])
        print(f"Évaluation : {total - echecs}/{total} contrôles réussis")
        if echecs:
            raise SystemExit(1)
        return
    print(f"Modèle : {args.model}\nAPI : {base_url}\n\n{TEXTE}", flush=True)
    for nom, retrait, attendus in [("Roman", False, ROMAN), ("Dramatisation", True, DRAMATISATION)]:
        print(f"\n{nom} — strip_incises={retrait}", flush=True)
        segments, _ = annoter(TEXTE, retrait, args.model, base_url)
        print(json.dumps(segments, ensure_ascii=False, indent=2), flush=True)
        verifier(segments, attendus)
    print("\nTest fonctionnel réussi : deux formats, schéma et émotions explicites vérifiés.")


if __name__ == "__main__":
    main()
