#!/usr/bin/env bash
# Vérifie qu'une PR part de la bonne branche.
#   PR vers main : seule la branche dev est acceptée.
#   PR vers dev  : la branche doit s'appeler <partie>/<type>/<fonctionnalité>/<personne>.
# Usage : verifier-branche.sh <branche cible> <branche de la PR>
set -euo pipefail

cible="$1"
source_pr="$2"

motif='^(web|etl|ia|contracts|infra|docs)/(dev|test|fix)/[a-z0-9]+(-[a-z0-9]+)*/[a-z0-9]+(-[a-z0-9]+)*$'

case "$cible" in
  main)
    if [[ "$source_pr" != "dev" ]]; then
      echo "::error::Seule la branche dev peut être fusionnée dans main (branche reçue : $source_pr)."
      exit 1
    fi
    ;;
  dev)
    if ! [[ "$source_pr" =~ $motif ]]; then
      echo "::error::Nom de branche incorrect : $source_pr"
      echo "Format attendu : <partie>/<type>/<fonctionnalité>/<personne>"
      echo "  partie : web, etl, ia, contracts, infra, docs"
      echo "  type   : dev, test, fix"
      echo "  fonctionnalité et personne : minuscules, chiffres et tirets"
      echo "Exemple : web/dev/page-catalogue/damien-13"
      exit 1
    fi
    ;;
  *)
    echo "Aucune règle de nommage pour une PR vers $cible."
    ;;
esac

echo "Branche correcte : $source_pr → $cible"
