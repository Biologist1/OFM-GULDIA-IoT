#!/usr/bin/env bash
# bash start_camiid_ofm.sh /path/to/CAMIID-Guldia [--integrated] [--camera]
set -euo pipefail
bridge="$(cd "$(dirname "$0")" && pwd)"
source_dir="${1:?CAMIID-Guldia klasörünü veya v20.1 kaynak klasörünü belirtin.}"
shift
if [[ -d "$source_dir/guldia/v20.1/source" ]]; then
    source_dir="$source_dir/guldia/v20.1/source"
fi
cd "$source_dir"
test -f camiid_d8.py || { echo "CAMIID v20.1 bulunamadı."; exit 1; }
python="${CAMIID_PYTHON:-python3}"
for arg in "$@"; do
    if [[ "$arg" == "--integrated" && -x .venv/bin/python ]]; then
        python="${CAMIID_PYTHON:-.venv/bin/python}"
    fi
    if [[ "$arg" == "--camera" && -z "${OFM_SNAPSHOT_URL:-}" ]]; then
        echo "Kamera için OFM_SNAPSHOT_URL gerekli."; exit 1
    fi
done
if ! "$python" -c 'import fastapi,uvicorn,PIL,numpy' 2>/dev/null; then
    echo "Seçili Python ortamına fastapi uvicorn pillow numpy kurun."; exit 1
fi
export PYTHONDONTWRITEBYTECODE=1
exec "$python" "$bridge/ofm_camiid.py" "$@"
