"""Point d'entrée de la partie IA pour l'annotation du texte."""

if __package__:
    from .lib.text.annotator import annotate_text
    from .lib.text.annotator.__main__ import main
else:
    from lib.text.annotator import annotate_text
    from lib.text.annotator.__main__ import main

__all__ = ["annotate_text", "main"]


if __name__ == "__main__":
    main()
