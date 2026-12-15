# Paired LeLaN grounding probes

**Question.** On a fixed archived LIMO camera image, how much does changing the instruction affect the suggested action? When the archived cup is on the left or right, does reflecting the image change the initial turn appropriately? What action does the same policy request for the one frame in which the recorded cup label is absent?

**Design fixed before the GPU pass.** Use all eight stored cup JPEGs from the indexed backup. Check each image hash against the previous offline replay. Extract the archived prompt and expected cup position from the associated labels.json. The eight captures consist of seven labeled present and one absent. One capture is the observation unit. Its horizontal mirror, three prompts, and repeated forward passes are paired transformations. They do not add independent captures.

For each source image and its mirror, run the archived “Approach the cup.” instruction, the bare target “cup” (same intended object), and “Approach the bottle.” (one noun replaced). The archive assigns no bottle target label to these images. The bottle substitution is strictly a prompt sensitivity control. Score cup first-turn direction on present annotations, flipping left/right on the mirrored image and preserving center. Center matches the pre-existing straight band of |ω| ≤ 0.01 rad/s. Record the two signed action components in physical units and store the full 24-step suggestion. Keep the absent cup as a separate outcome with no expected turn.

Use the frozen external Mobiπ checkpoint, FP32, batch size one, TF32 disabled, same RGB preprocessing, and no prompt cache. Run every case twice on the same Jetson process. The second pass reverses the order. The results are deterministic paired model outputs. Compare first-action and full-horizon differences between prompts against observed repeat variation. Record signed forward and yaw predictions on the absent frame in both views. Report observed categories, without treating a speed, a mirrored view, or model repeatability as an object-presence confidence score. No physical commands, ROS input, public upload, fit to target labels or movement occur.

## Reproduction

Read the [checkpoint and runtime manifest](../../model_manifests/lelan.md). Use a new external input directory and a new private output directory. Set `ARCHIVE` to the unmodified extensionless backup. Set `ARTIFACTS`, `LOCAL_GPU_IMAGE` and `CHECKPOINT_SHA256` as in the manifest. Set `OUTPUT` to an empty writable directory outside the historic experiment. From the authorized checkout, run the following in bash.

```bash
python3 -B code/edge_benchmark/lelan_grounding.py prepare \
    --archive "$ARCHIVE" \
    --replay PROJECT_RECOVERY/experiments/EXP_EDGE_20261211_LELAN/historical-cup/predictions.json \
    --out "$ARTIFACTS/grounding-inputs"
docker run --rm --pull=never --network none --read-only --runtime nvidia \
    --user "$(id -u):$(id -g)" --group-add "$(stat -c '%g' /dev/nvmap)" --cap-drop ALL \
    --security-opt=no-new-privileges --pids-limit 128 --memory 4g \
    --tmpfs /tmp:rw,noexec,nosuid,size=64m --env CUDA_CACHE_DISABLE=1 \
    --env PYTHONDONTWRITEBYTECODE=1 --env PYTHONPATH=/assets/lelan/train:/assets/clip:/assets/deps \
    --volume "$ARTIFACTS:/assets:ro" --volume "$(pwd)/code/edge_benchmark:/bench:ro" \
    --volume "$OUTPUT:/out:rw" --entrypoint /usr/bin/python3 "$LOCAL_GPU_IMAGE" \
    -B /bench/lelan_grounding.py predict --weights /assets/lelan_finetuned.pth \
    --sha256 "$CHECKPOINT_SHA256" --inputs /assets/grounding-inputs --out /out/run
python3 -B code/edge_benchmark/lelan_grounding.py analyze "$OUTPUT/run/predictions.json"
```

The account used for the container already belonged to the GPU device group. No robot interface was mounted or ROS process started. Raw evidence in this directory belongs to the actual archived inputs and original run.
