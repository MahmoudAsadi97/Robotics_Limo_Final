#!/usr/bin/env bash
# Exercise the integration on saved images and a synthetic room without robot devices.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
root=$(cd -- "$here/../.." && pwd -P)
saved="$root/PROJECT_RECOVERY/experiments/EXP_INTEGRATION_025"
out=$(mktemp -d)
echo "Results directory: $out"
case ${1:-replay} in
    replay)
        cp "$saved/visible.json" "$saved/absent.json" "$out/"
        ;;
    models)
        ref_tree=${REF_TREE:-/home/student/.local/share/limo-nav-reference-review-i5_gflxg/backup/Labo_ROS_Mahmoud_Tofa_Oscar}
        scenes="$ref_tree/Mahmoud_Files/limo_nav/results"
        bash "$here/run_instruction.sh" "$scenes/cup-20261209-231221/cup-absent/frame.jpg" 'Approach the cup.' > "$out/absent.json"
        bash "$here/run_instruction.sh" "$scenes/cup-visible-20261209-234054/center/frame.jpg" 'Approach the cup.' > "$out/visible.json"
        ;;
    *) echo 'Usage: rehearse.sh [replay|models]' >&2; exit 2 ;;
esac
bash "$here/run_ros.sh" "$out/absent.json" > "$out/absent-route.json" 2> "$out/absent-ros.log"
bash "$here/run_ros.sh" "$out/visible.json" > "$out/room.json" 2> "$out/room-ros.log"
python3 -B "$here/export_map.py" "$out/room.json" "$out/map"
python3 - "$out" <<'PY'
import json, sys
from pathlib import Path
out = Path(sys.argv[1])
absent = json.loads((out/'absent-route.json').read_text())
room = json.loads((out/'room.json').read_text())
if absent['target_status'] != 'target_missing' or absent['routes_requested'] != 0:
    sys.exit('Target absence rehearsal failed')
if room['selected'] != 'cup' or room['routes']['blocked']['poses'] or room['command_publications']:
    sys.exit('Integration rehearsal failed')
print('Mapped simulated room. Clear route and obstacle detour reached the fixture goal.')
print('Blocked passage and absent target produced no route. Wheel commands published: 0.')
print('Map:', out/'map/room.yaml')
PY
