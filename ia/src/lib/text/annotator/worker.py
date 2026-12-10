"""Entrée du processus LLM isolé, autonome par rapport aux commandes du prototype."""

import sys
from pathlib import Path

from .annotator import worker

if __name__ == "__main__":
    worker(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4], int(sys.argv[5]))
