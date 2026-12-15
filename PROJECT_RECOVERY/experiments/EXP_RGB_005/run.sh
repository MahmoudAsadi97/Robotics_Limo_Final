#!/usr/bin/env bash
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
umask 077
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
python3 -B "$here/prepare.py" "$scratch"
bash "$scratch/probe/run.sh" "$@"
