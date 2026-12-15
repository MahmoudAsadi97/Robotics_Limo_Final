#!/usr/bin/env bash
# stdout is an ephemeral RGB pipe. Only metadata and diagnostics go to stderr.
set -euo pipefail
if [[ ! -p /dev/fd/1 ]]; then
    echo "Camera output requires an anonymous pipe to the in-memory consumer." >&2
    exit 2
fi
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
umask 077
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
python3 -B "$here/camera_prepare.py" "$scratch"
bash "$scratch/probe/run.sh" "$@"
