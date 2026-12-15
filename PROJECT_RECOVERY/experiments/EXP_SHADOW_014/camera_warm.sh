#!/usr/bin/env bash
set -euo pipefail
if [[ $# != 1 || ( $1 != fixture && $1 != capture-approved ) || ! -p /dev/fd/1 ]]; then
    echo 'Usage: camera_warm.sh fixture|capture-approved, with RGB stdout connected to a pipe' >&2
    exit 2
fi
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
umask 077
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
python3 -B "$here/warm_prepare.py" "$scratch"
bash "$scratch/probe/run.sh" "$1"
