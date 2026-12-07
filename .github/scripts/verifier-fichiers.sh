#!/usr/bin/env bash
# Refuse les fichiers qui ne doivent jamais entrer dans le dépôt public :
# secrets, audio, poids de modèles, livres, bases de données, données de l'ETL, fichiers trop lourds.
# Usage : verifier-fichiers.sh <commit de base>   (compare la base au commit courant)
set -euo pipefail

base="$1"
taille_max=$((5 * 1024 * 1024))   # 5 Mo
erreurs=0

refuser() {
  echo "::error file=$1::$2 : $1"
  erreurs=$((erreurs + 1))
}

while IFS= read -r -d '' fichier; do
  nom=$(basename "$fichier")
  minuscule=$(printf '%s' "$fichier" | tr '[:upper:]' '[:lower:]')

  # Secrets : .env et *.env, sauf le modèle .env.example
  if [[ "$nom" == ".env" || "$nom" == *.env ]]; then
    refuser "$fichier" "Fichier de secrets interdit"
    continue
  fi

  case "$minuscule" in
    *.wav|*.mp3|*.flac|*.m4b|*.m4a|*.ogg|*.opus)
      refuser "$fichier" "Fichier audio interdit" ;;
    *.pt|*.pth|*.safetensors|*.ckpt|*.onnx|*.bin|*.gguf)
      refuser "$fichier" "Poids de modèle interdit" ;;
    *.epub)
      refuser "$fichier" "Livre interdit" ;;
    *.sqlite3|*.db)
      refuser "$fichier" "Base de données interdite" ;;
    etl/data/*|ia/models/*|ia/checkpoints/*|web/media/*)
      refuser "$fichier" "Dossier de données interdit" ;;
  esac

  if [[ -f "$fichier" ]]; then
    taille=$(wc -c < "$fichier" | tr -d ' ')
    if (( taille > taille_max )); then
      refuser "$fichier" "Fichier de plus de 5 Mo"
    fi
  fi
done < <(git diff -z --name-only --diff-filter=AMR "$base"...HEAD)

if (( erreurs > 0 )); then
  echo "$erreurs fichier(s) refusé(s)."
  exit 1
fi
echo "Aucun fichier interdit."
