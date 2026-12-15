# External artifacts and restoration

The follow-up [compact text export and TensorRT measurements](experiments/EXP_HYBRID_MEMORY_002/procedure.md), [masked synthetic training checkpoint](experiments/EXP_MASKED_TRAIN_001/procedure.md), [presence study](experiments/EXP_PRESENCE_20261211_CUP/procedure.md) and [DDS recording rehearsal](experiments/EXP_DDS_FIXTURE_001/procedure.md) have separate provenance and recovery records. The same-host follow-up archive is listed in the [handover](HANDOVER.md).

The five supplied files are the masters for the reference audit. They were untracked in the user's original checkout. Their individual names, byte sizes and full SHA-256 digests are recorded in [sources.json](evidence/references/sources.json). Selected archive members have exact internal paths, byte sizes and SHA-256 digests in [members.csv](evidence/references/members.csv). The outer hashes also cover members excluded from the index, including archived `.git` metadata, virtual environments, generated caches, simulation models and decorative textures.

| Identifier | Format and origin | Bytes | Recovery and usage |
| --- | --- | ---: | --- |
| Proposal | Supplied, one-page PDF 1.4 | 45,536 | Restore the file recorded as `proposal`. Also embedded byte-identically in `backup`. Academic use, redistribution rights unspecified. |
| Team roles | Supplied, one-page PDF 1.4 | 3,242 | Restore `team`, also byte-identical in `backup`. Same distribution restriction. |
| Historical project backup | Extensionless ZIP `LIMO-NAV-full-backup-test_V` | 149,079,678 | Restore intact, verify SHA-256. Outer ZIP includes source, prior results, local environments, team assets and archival histories. Treat as private. |
| Group lab workspace | Supplied lab group ZIP | 346,799 | Includes the Apache-2.0 ROS student package, two occupancy maps, configuration and Howest brief. Retain the package license and original attribution. No general rights statement for all other contents. |
| Assignment report and media | Supplied assignment ZIP | 15,436,646 | Retain privately with report DOCX, six PNG and three MP4 files. Images and videos may identify people or locations. Distribution permission unknown. |

## Selected payloads and measurements

| Payload in backup | Creation, compatibility and known scope |
| --- | --- |
| `saved_image_test/detector.onnx` | 9,771,487 B. SHA-256 `43449de95b7c7ccf81203966c61f482c57e9c3e40982603af84bd728e08be5bc`. Archiver describes YOLO26n from Ultralytics 8.4.0, opset 13, static 320×320 batch one, one-to-one head before top-k. Provides detector output only. Archive README attributes AGPL-3.0. Preserve that notice and consult the original terms before distributing weights. |
| `saved_image_test/bus.jpg`, `bus_rgb_chw.npy`, `hashes.json` | Saved public bus image and 320×320 letterboxed RGB CHW uint8 input from Ultralytics v8.4.0. Normalize by 255 for the original detector. The nested `LIMO_detector_test.zip` also carries the model, inputs and archived check script. Source URLs are in its README. |
| `saved_image_test/jetson-timing-*.zip`, `detector-result-*.zip` | Historical nested detector summaries, raw latencies and detection JSON. Identified by original UTC creation timestamps in filenames. Raw timing samples are archived. Engine SHA-256 identifiers in summaries refer to engines built for those historical sessions. No corresponding engine plans were found. Rebuild on the intended device from the verified ONNX, matching preprocessing, precision, TensorRT and CUDA compatibility, before a fresh comparison. |
| `Mahmoud_Files/limo_nav/results/cup-*` and `robot-stationary-*` | Recorded stamped JPEG/RGB, JSON scan/labels, prior CSVs and host/sensor reports for historical stationary checks. Restore nested member paths from `members.csv`. Match frames and scans with stamps. Action samples are absent. Treat camera recordings as private. |
| Simulated small-house world | Restore `limo-api-test/simulation/limo_sim/worlds/small_house` with original `NOTICE` and `LICENSE`. Upstream world/model/photo assets identified as AWS RoboMaker MIT No Attribution. Occupancy map identified as Apache-2.0 at `easynav_playground_kobuki` revision `cf9e7493a4da1d4da8eaecf83000aa2d980e4703`. |
| ROS maps, patrol, logs and assignment videos | Restore Nov lab and assignment ZIP members, using their independent source IDs. The two PGM maps use 0.05 m/pixel and must be paired with their own YAML. Lab video filenames are exercise IDs and document older robot conditions. |

## Restore without running archived software

On this robot the supplied originals were found in `/home/student/limo_nav`. The private extracted review directory for this session was `/home/student/.local/share/limo-nav-reference-review-i5_gflxg`. On a new machine, choose an existing directory containing the five files. Run the following in the project checkout. The first command checks the five hashes and each outer ZIP CRC, then recalculates the historical detector latency and scan pairing summary. The comparison succeeds silently when the historical results match. The optional second command also creates a fresh mode-0700 review directory outside Git and prints its path. It copies regular files without restoring shell execution bits, embedded Git metadata, virtual environments or links.

```bash
REFERENCE_SOURCE=/path/to/five-supplied-files
python3 PROJECT_RECOVERY/scripts/inspect_references.py "$REFERENCE_SOURCE" | diff - PROJECT_RECOVERY/evidence/references/historical_reanalysis.json
python3 PROJECT_RECOVERY/scripts/inspect_references.py "$REFERENCE_SOURCE" --extract-under /tmp
```

A sealed copy of the masters on a user-controlled second device or approved institutional store is needed for disaster recovery. Compare both sets of SHA-256 values before retiring either copy. No external transfer, off-robot retention or access by another machine was verified in this session. Keep recordings, archive histories, credentials, generated engines and container layers out of Git. Only source, public identifiers, summaries and manifest records belong in this recovery checkout.

## Artifacts the five supplied references do not provide

The archive review found no released LeLaN, ViNT or LightNav checkpoint, LIMO fine-tuned navigation checkpoint, labeled 30–60-trajectory teleoperation corpus, completed three-way comparison, ROS bag/MCAP, or production TensorRT navigation engine. The ONNX model is a detector. The deliberately synthetic fixture in `proposal-demo.*` is recoverable but cannot supply learned-policy performance. The embedded `.cup-cpu` environment is an old Python 3.8 installation for detector work. Restore dependencies from versioned distributions into an isolated environment, instead of reusing virtual-environment links or copied native libraries.

The tracked [public LeLaN experiment report](../code/edge_benchmark/results/lelan_mobipi_public_bearings.md) records the external Stanford Mobiπ checkpoint SHA-256 `654fa4f4c26f01f1c99451c1d1ed3ef9f2a470f065cf1c3681b73673963f8a48`, upstream code revision, named public inputs and run links. For weights, generated engines, training data or benchmark payloads acquired after this reference audit, consult the session's [model manifests](model_manifests/) and [experiment index](EXPERIMENT_INDEX.md). Record the real source/version, checksum, bytes, compatible runtime, license, generating command and external storage location with every new artifact.

## Derived assets from this session

The [edge model manifest](model_manifests/lelan.md) and [export procedure](experiments/EXP_EDGE_20261211_ONNX/procedure.md) identify pinned CLIP/LeLaN sources, deployment image, checkpoint, ONNX export and device-specific engine. Engine SHA-256 a96727c4667b6ec8c1fc2c0f84d75ed788def1e5e6bb90e19ca1a282fe1d91d0, 54,315,010 bytes; use only with validated matching runtime or rebuild. The FP16 policy head still requires a text encoder or validated prompt embeddings. The 705,175,801-byte synthetic training rehearsal checkpoint has its own [digest](experiments/EXP_TRAIN_FIXTURE_001/training.json), [private path](experiments/EXP_TRAIN_FIXTURE_001/artifact-location.txt) and [regeneration recipe](experiments/EXP_TRAIN_FIXTURE_001/procedure.md). It serves code-path verification only. The authors' original single-frame weights were unavailable to the user on 11 Dec 2026. Do not list the Stanford artifact as the authors' pretrained checkpoint or assume permission to redistribute either model.
