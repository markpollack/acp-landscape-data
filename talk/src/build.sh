#!/usr/bin/env bash
# Build talk/acp-landscape-2026-11.pdf from talk/src/deck.html with headless Chrome.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
chrome="$(command -v google-chrome || command -v chromium || command -v chromium-browser)"
"$chrome" --headless=new --disable-gpu --no-pdf-header-footer --virtual-time-budget=5000 \
  --allow-file-access-from-files \
  --print-to-pdf="$here/../acp-landscape-2026-11.pdf" "file://$here/deck.html" 2>/dev/null
echo "wrote $here/../acp-landscape-2026-11.pdf"
