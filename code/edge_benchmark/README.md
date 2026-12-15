# Offline inference benchmark

Run from the repository root with Python 3.8 or newer. The built-in CPU example times a dot product on two fixed three-number inputs. It exercises warmup, sample selection, timing and CSV reporting using the Python standard library.

```bash
python3 code/edge_benchmark/bench.py --kind smoke --config cpu-smoke --output /tmp/limo-bench.csv
python3 -m unittest discover -s code/edge_benchmark -p 'test_*.py'
```

Each completed run appends one summary row and creates the parent directory if needed. Keep the output outside the inputs directory. Compare rows with matching device, hardware, scope, power mode, input fingerprint, and run counts. Use a distinct configuration label for each model version, precision and runtime. On the robot also log JetPack, runtime versions, clock, fan and thermal conditions with the results.

## Model runs

- For YOLO detection, use `--kind yolo`. For LightNav inference, use `--kind lightnav` with end-to-end scope. See [MODELS.md](MODELS.md).
- For speech recognition, use `--kind moonshine`. See [MOONSHINE.md](MOONSHINE.md).
- For another policy, supply the matching weights and preprocessing through a Python adapter. The example below assumes your team provides a module named `team_policy` on `PYTHONPATH` that implements the contract below.

```bash
python3 code/edge_benchmark/bench.py \
  --kind lelan --adapter team_policy:load --model /data/models/policy.pt \
  --device cuda:0 --scope model-only --inputs /data/fixed-frames \
  --hardware orin-nano --config lelan-fp32 --tegrastats \
  --output results/bench.csv
```

### Adapter contract

The runner calls `load(*, model: pathlib.Path, device: str, scope: str)` once. The returned object supplies the following attributes and methods.

- `extensions` optionally lists sample suffixes such as `(".png", ".jpg")`. The runner selects matching files recursively, in relative-path order. Supply one fixed example per file. A clip or a manifest can represent a frame history.
- `prepare(path)` returns one preloaded sample. For model-only scope, complete preprocessing and device transfer here. For end-to-end scope, preload the source data here and include decoding, preprocessing, inference and application output conversion in the timed call as appropriate. Record the chosen boundary with your adapter.
- `predict(sample)` runs one batch of size one. Adapters using lazy generators must consume their output before returning. Load the model in inference/evaluation mode. Reject unsupported devices, scopes and model formats explicitly.
- `synchronize()` waits for all the adapter's pending work to finish (a no-op for synchronous CPU inference). CUDA adapters should synchronize the selected device. The timer starts after synchronization and includes the synchronization after prediction.

### Measurement protocol and CSV

By default the runner discards 50 warmup predictions and times 1,000 sequential predictions, following D7. To run the shorter issue #27 configuration, pass `--warmup 20 --runs 200`. The timed sequence restarts at the first preloaded input and cycles through the set. Order and file contents determine `inputs_sha256`. For one complete pass over the fixed set, set `--runs` to its size. Keep the whole set small enough to preload on the target device.

Latencies use a monotonic timer. Percentiles use linear interpolation at rank `(n − 1) × p`, standard deviation uses the population formula, and `hz` equals 1,000 divided by mean latency in milliseconds. This rate measures sequential offline predictions. Measure live ROS publication rates separately during integration. Record at least two comparable runs to assess the issue's 10% repeatability criterion.

`model_size_mb` uses decimal megabytes for the supplied file or all files in a supplied model directory. Use a directory containing only the artifact and files it needs. `process_peak_rss_mb` uses the operating system's lifetime peak RSS for the runner process (decimal MB, where supported). `--power-mode` records the observed mode verbatim.

On Jetson, `--tegrastats` starts a 100 ms sampler before loading the model. `baseline_ram_mb`, `peak_ram_mb`, and `peak_minus_baseline_ram_mb` use the whole-system RAM figures reported by tegrastats. The peak covers setup, input preloading, warmup and timed predictions. `mean_module_power_mw` is the mean of the input-rail samples over that same window where supported. Inspect `telemetry_status` and sample count for each row. Empty values indicate unavailable measurements. For the placement trial, start the required background ROS and model services before the run so they contribute to the total system peak.

[D7 in the branch decision record](../../docs/edge_decisions.md#d7-benchmark-protocol) · [Benchmark issue #27](https://github.com/mahmoud-oscar-tofa/limo_nav/issues/27)
