#!/usr/bin/env bash
# Run from the GULDIA project root, with its three model services running.
set -euo pipefail
bridge="$(cd "$(dirname "$0")" && pwd)"
root="${GULDIA_ENV_ROOT:-$HOME/zahoor-microscopy-ai}"
python="$root/.venv/bin/python"
test -f guldia_biology.py || { echo "GÜLDİA dizininden çalıştırın."; exit 1; }
for url in http://127.0.0.1:7867/health http://127.0.0.1:7866/ http://127.0.0.1:7865/health; do
    curl --noproxy '*' -fsS --max-time 5 "$url" >/dev/null || { echo "Servis hazır değil: $url"; exit 1; }
done
export OFM_BUILD_DIR
OFM_BUILD_DIR="$(mktemp -d)"
trap 'rm -f "$OFM_BUILD_DIR/guldia_ofm.py" "$OFM_BUILD_DIR/guldia_ofm.html"; rmdir "$OFM_BUILD_DIR"' EXIT
export PYTHONDONTWRITEBYTECODE=1 GULDIA_RAG_SHADOW=1
export PYTHONPATH="$OFM_BUILD_DIR:$bridge:$PWD${PYTHONPATH:+:$PYTHONPATH}"
"$python" "$bridge/ofm_bridge.py"
"$python" -m uvicorn guldia_ofm:app --app-dir "$OFM_BUILD_DIR" --host 127.0.0.1 --port 7863
