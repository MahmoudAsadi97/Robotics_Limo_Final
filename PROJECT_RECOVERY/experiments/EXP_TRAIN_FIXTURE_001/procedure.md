# Supervised training-code rehearsal on deliberately synthetic records

Four generated CDR MCAPs, each 24 constant-color frames with one literal prompt and fixed mathematical target actions. Use the four colors red, blue, green and white; synthetic0..3, grouping g0,g1,g2,g0 in that order. The generator is `write_fixture` in code/demonstrations/test_prepare.py with topics /rgb,/action,/instruction. Create the four unique files and index, pass max label age 100 ms, seed 42, provenance synthetic to prepare.py. Result is one complete horizon per trajectory. The grouped split placed one window in train, one in validation and two in held-out test. Original input digests and split membership are in manifest.json.

Using the existing nanoowl image ID in model_manifests/lelan.md, create an ephemeral compute-only process, disable network, mount assets and code read-only and use a private writable external output. With pinned CLIP/LeLaN/deps on PYTHONPATH run the following training entry (dataset, weights and run paths are mount-relative). CPU execution on this Jetson used two threads; the log records incidental CUDA capability warnings in the image. No ROS runtime, sensors or motor control were involved.

```bash
python3 code/demonstrations/finetune.py "$DATASET" "$MOBIPI_WEIGHTS" "$NEW_RUN" \
  --weights-sha256 654fa4f4c26f01f1c99451c1d1ed3ef9f2a470f065cf1c3681b73673963f8a48 \
  --provenance synthetic --epochs 2 --device cpu
python3 code/demonstrations/evaluate_actions.py "$DATASET" "$NEW_RUN/best.pth" \
  --weights-sha256 "$RESULT_DIGEST" --provenance synthetic \
  --training-record "$NEW_RUN/training.json" --device cpu
```

The runner updated the learned action head and chose epoch two on validation. A separate process loaded the saved checkpoint strictly and evaluated the two held-out trajectories. Console logs, full training metadata and both evaluator records are preserved; verified_held_out.json comes from the revision that binds the checkpoint to its training manifest. The checkpoint (705,175,801 bytes) and fixture bags stay in the directory in artifact-location.txt. training.json provides the checksum and initialization. These are engineering fixtures. Training loss, first-step errors and test MAE from this folder do not convey navigation quality. Never deploy the synthetic checkpoint on the robot.
