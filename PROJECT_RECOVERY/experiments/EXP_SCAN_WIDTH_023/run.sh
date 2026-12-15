#!/usr/bin/env bash
# Reuse the reviewed scanner sandbox with this experiment's observer and claim.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
sandbox="$here/../EXP_SHADOW_014/scan.sh"
expected=403fe6ab0c7ae23021f3899eb17e7a9fb8efb21b8780b7f1dbc6e9e45f93b57b
actual=$(sha256sum "$sandbox")
[[ ${actual%% *} == "$expected" ]]
# The sandbox resolves its read-only mounts relative to $0.
exec bash -c "$(cat "$sandbox")" "$here/run.sh" "$@"
