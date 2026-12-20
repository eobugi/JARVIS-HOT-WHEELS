#!/bin/bash
# Run only on an explicit request; no software installation and no production writes.
set -euo pipefail
umask 077
cd -- "$(dirname -- "$0")"
if ! command -v python3 >/dev/null || ! python3 -c 'import PIL' >/dev/null 2>&1; then
  echo 'Brak Python 3 lub Pillow. Niczego nie instalowano. Skontaktuj się z operatorem projektu.'
  exit 1
fi
export PYTHONPATH="$PWD/NAKLADKA/HOT_WHEELS_V104_PREVIEW"
root="$HOME/Downloads/JARVIS HOT WHEELS/FANDOM_REFERENCJE_V709"
read -r -p 'Numer partii (1..369, Enter = 1): ' batch
batch=${batch:-1}
read -r -p 'Kontakt dla Wikimedia (adres projektu lub kontakt operatora): ' contact
if [[ -z "$contact" ]]; then echo 'Kontakt wymagany. Przerwano.'; exit 1; fi
python3 -m jarvis_hw.fandom_batch_v709 run catalog_index.json "$root" --batch "$batch" --contact "$contact"
report="$root/inventory_$(date +%Y%m%d_%H%M%S)_$$.json"
python3 -m jarvis_hw.fandom_batch_v709 inventory catalog_index.json "$root" "$report" --html
if [[ "$(uname -s)" == Darwin ]]; then open "$root/review_$(basename "$report" .json).html"; fi
printf '\nRaport: %s\n' "$report"
