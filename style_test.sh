#!/usr/bin/env bash
# Render the same card in every handwriting style at one bias.
# Writes only SVG files to the root of the output folder.
# Usage: bash style_test.sh [BIAS] [OUT_DIR]
set -euo pipefail

BIAS="${1:-0.95}"
OUT_ROOT="${2:-styletest}"
SEED="${3:-7}"

CARD_TEXT="$(printf '%s\n' \
  '<> # Murder at the' \
  '<> # Masquerade Ball' \
  '<> The last night of the year, at the Lilac Palace.' \
  '<> ^1.4^ Reed Allaboutit')"

mkdir -p "$OUT_ROOT"

for s in $(seq 0 12); do
  echo "style $s, bias $BIAS, seed $SEED -> $OUT_ROOT/style-$s.svg"
  JINGLE_HANDWRITING__STYLE="$s" \
  JINGLE_HANDWRITING__BIAS="$BIAS" \
  JINGLE_HANDWRITING__SEED="$SEED" \
  JINGLE_PAPER__WIDTH=105 \
  JINGLE_PAPER__HEIGHT=148 \
  uv run jingle-scribble card \
    --text "$CARD_TEXT" \
    --out "$OUT_ROOT/.tmp"
  mv "$OUT_ROOT/.tmp/card.svg" "$OUT_ROOT/style-$s.svg"
  rm -rf "$OUT_ROOT/.tmp"
done

echo "done: $OUT_ROOT"
