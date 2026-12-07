#!/bin/sh
# Rebuilds the four French layers from local sources (nothing is downloaded).
#
# Required environment variables (folders on your machine, read only):
#   TWOS   English TWoS 2.2.27 Full content (extracted installer, or a clean
#          SH5 + TWoS 2.2.27 install before any French mod)
#   OLDFR  folder holding Choum's 2.2.12 French mods and "95- Clavier FR-2017-03"
#   BK     JSGME !BACKUP of an install where "A. TWOS 2.2.12 FRA" was enabled
#          (English 2.2.12 baseline, files named "<file>.A. TWOS 2.2.12 FRA")
# Optional: OUT (default ./dist/layers), WORK (default ./dist/work)
set -e
: "${TWOS:?set TWOS}" "${OLDFR:?set OLDFR}" "${BK:?set BK}"
HERE=$(cd "$(dirname "$0")" && pwd)
R="$HERE/tools/sh5_fr_pack.py"; M="$HERE/translations/manual"
OUT=${OUT:-$HERE/dist/layers}; WORK=${WORK:-$HERE/dist/work}
mkdir -p "$WORK"; rm -rf "$OUT"
python -B "$R" --target "$TWOS" --exclude TWoS_Parts --fr "$OLDFR/A. TWOS 2.2.12 FRA" --fr "$OLDFR/95- Clavier FR-2017-03" \
  --keyboard "$OLDFR/95- Clavier FR-2017-03" --baseline-dir "$BK" --baseline-suffix "A. TWOS 2.2.12 FRA" \
  --upc-fr "$OLDFR/Equipment upgrade 1.4 FRA" --upc-fr "$OLDFR/Equipment upgrade 1.4+Reworked Morale and Abilities1.1 FRA" \
  --upc-fr "$OLDFR/R.S.D 5.7.1 FRA" \
  --manual "$M/global.tsv" --manual "$M/radio.tsv" --manual "$M/base.tsv" --manual "$M/upc.tsv" \
  --out "$OUT/TWoS 2.2.27 FR" --report "$WORK/base.json" --todo "$WORK/base_todo.tsv"
python -B "$R" --target "$TWOS/TWoS_Parts/TWoS  Real Navigation" --fr "$OLDFR/A. TWOS 2.2.12 FRA" \
  --fr "$OLDFR/B. TWOS 2.2.12 - TDW Real Navigation FRA" --keyboard "$OLDFR/95- Clavier FR-2017-03" \
  --baseline-dir "$BK" --baseline-suffix "A. TWOS 2.2.12 FRA" \
  --manual "$M/global.tsv" --manual "$M/radio.tsv" --manual "$M/realnav.tsv" \
  --out "$OUT/TWoS  Real Navigation FR" --report "$WORK/realnav.json" --todo "$WORK/realnav_todo.tsv"
python -B "$R" --target "$TWOS/TWoS_Parts/TWoS  Encrypted BdU Orders" --fr "$OLDFR/C. TWOS 2.2.12 FRA- Encrypted BdU Orders" \
  --manual "$M/global.tsv" --manual "$M/radio.tsv" --manual "$M/bdu.tsv" \
  --out "$OUT/TWoS  Encrypted BdU Orders FR" --report "$WORK/bdu.json" --todo "$WORK/bdu_todo.tsv"
python -B "$HERE/tools/docs_pack.py" "$TWOS" "$HERE/translations/docs" "$OUT/TWoS 2.2.27 FR - Documentation"
OUT="$OUT" WORK="$WORK" python -B "$HERE/tools/verify.py"
