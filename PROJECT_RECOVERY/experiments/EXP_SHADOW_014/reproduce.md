# Reproduce the stationary integration check

Use the private Mahmoud_Dev project checkout. The real-sensor runner requires the matching Jetson, both named sensors free, the existing reviewed container images and the model artifacts listed in the policy fixture. The controls remain in the configuration used for the recorded five-second scan sessions. The default `run.py` reproduces the first-buffer strategy; the warm option selects the four-buffer implementation. A new sensor run writes a unique directory. It only receives sensor and compute device grants. [Procedure](proposal.md) · [Model and sensor fixtures](fixture/README.md) · [Camera selector](warm_procedure.md)

Hardware-free checks and replay of the final three acquisitions:

```bash
exp=PROJECT_RECOVERY/experiments/EXP_SHADOW_014
python3 -B -m unittest discover -s "$exp" -v
python3 -B "$exp/verify.py" "$exp/live-20261211T121946Z-28h37wzm" "$exp/live-20261211T122044Z-4void5pf" "$exp/live-20261211T122108Z-lsk8wmja"
```

A new stationary observation on the specified robot:

```bash
python3 -B PROJECT_RECOVERY/experiments/EXP_SHADOW_014/run.py --warm-camera
```

Each completed run records the data available at the time of the decision in `bundle.json`, with the full five-second scan trace in `scan.json`. Both logs contain only metadata, LiDAR ranges and model outputs. Final device-release checks and all component exits are in the live directory. Camera pixels are never written to disk. The first-buffer attempt includes its original orchestrator and evaluator in `source-at-run/`. The initial three-slot warm selector source is likewise archived with its failed run. [Full series](results.md)
