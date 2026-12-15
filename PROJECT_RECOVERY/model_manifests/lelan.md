# LeLaN single-frame checkpoint and runtime

The selected implementation is the upstream single-frame policy loaded through the existing branch adapter. The artifact exercised on this robot is Stanford's frozen Mobiπ simulation fine-tune. The academic comparison still needs an original pretrained checkpoint, a team-fine-tuned checkpoint and equivalent held-out LIMO trials. The authors' single-frame release folder redirected this session's anonymous HTTPS request to Google sign-in. Person A can supply an authorized copy and its provenance. [Authors' release](https://github.com/NHirose/learning-language-navigation#loading-the-model-weights) · [Mobiπ release](https://github.com/yjy0625/mobipi/tree/19b130b8ada3f7e029918449c12d433e9e629ca1#25-running-lelan)

| Artifact | Revision or fingerprint | Recovery |
| --- | --- | --- |
| Mobiπ single-frame LeLaN | 453,508,920 bytes, SHA-256 `654fa4f4c26f01f1c99451c1d1ed3ef9f2a470f065cf1c3681b73673963f8a48` | [Stanford checkpoint](https://download.cs.stanford.edu/juno/mobipi/lelan/lelan_finetuned.pth) |
| LeLaN FP32 architecture | `a41d478cb966eabce78af2b79e6cbfef3aebd589`, MIT code | [Official upstream](https://github.com/NHirose/learning-language-navigation/tree/a41d478cb966eabce78af2b79e6cbfef3aebd589) |
| OpenAI CLIP model class and tokenizer | `d05afc436d78f1c48dc0dbf8e5980a9d471f35f6`, MIT code | [Official CLIP](https://github.com/openai/CLIP/tree/d05afc436d78f1c48dc0dbf8e5980a9d471f35f6) |
| EfficientNet-PyTorch Python import | v0.7.1, sdist SHA-256 `00b9b261effce59d2d47aae2ad238c29a2a65175470f41ada7ecac439b7c1ee1` | [PyPI package](https://pypi.org/project/efficientnet-pytorch/0.7.1/#files) |
| Public RGB and annotated prompts | COCO mirror `597a114549f376f20ab93a84f776f588c99163e3`, manifest `89536f3aa85b238c3e690d7ec1ea3f1c8db2bf408ae390101b926371ceac1a2d` | [Pinned public inputs](https://github.com/lightly-ai/coco128_yolo/tree/597a114549f376f20ab93a84f776f588c99163e3/object_detection) |
| Existing Jetson image | local `dustynv/nanoowl:r35.4.1`, image ID `sha256:b1b713d9c0dcdb03d25a6fbe79c302f31257fe4301edccc5e8251a7cfe55b305` | Match L4T, torch, CUDA and GPU access on the destination. Record the new image ID for each run. Image import or shared image installation needs operator approval. |

This session's material is in the private external directory `/home/student/limo-edge-artifacts.vaDkd2GH`. Its binary artifacts stay outside Git. Mobiπ's repository carries the MIT code license. Its separate download does not state distinct checkpoint redistribution terms in the linked instructions. Restore from the publisher and review permissions before redistribution. COCO images retain their individual licenses. [Mobiπ software license](https://github.com/yjy0625/mobipi/blob/19b130b8ada3f7e029918449c12d433e9e629ca1/LICENSE) · [COCO terms](https://cocodataset.org/#termsofuse)

## Reproduction on a compatible Jetson

Use a fresh private directory on the destination with room for the checkpoint, source and logs. Run the following in bash from the authorized branch root. Upstream code is imported only for the model. The disposable container has no network, serial device, ROS socket or actuator mount. The published LeLaN deployment scripts start ROS 1 robot control and are excluded from this procedure.

```bash
export ARTIFACTS=$(mktemp -d)
export CHECKPOINT_SHA256=654fa4f4c26f01f1c99451c1d1ed3ef9f2a470f065cf1c3681b73673963f8a48
curl -fL --retry 2 https://download.cs.stanford.edu/juno/mobipi/lelan/lelan_finetuned.pth -o "$ARTIFACTS/lelan_finetuned.pth"
printf '%s  %s\n' "$CHECKPOINT_SHA256" "$ARTIFACTS/lelan_finetuned.pth" | sha256sum --check
git init -q "$ARTIFACTS/lelan"
git -C "$ARTIFACTS/lelan" fetch --depth=1 https://github.com/NHirose/learning-language-navigation.git a41d478cb966eabce78af2b79e6cbfef3aebd589
git -C "$ARTIFACTS/lelan" checkout -q --detach FETCH_HEAD
git init -q "$ARTIFACTS/clip"
git -C "$ARTIFACTS/clip" fetch --depth=1 https://github.com/openai/CLIP.git d05afc436d78f1c48dc0dbf8e5980a9d471f35f6
git -C "$ARTIFACTS/clip" checkout -q --detach FETCH_HEAD
curl -fL https://files.pythonhosted.org/packages/2e/a0/dd40b50aebf0028054b6b35062948da01123d7be38d08b6b1e5435df6363/efficientnet_pytorch-0.7.1.tar.gz -o "$ARTIFACTS/efficientnet.tar.gz"
printf '%s  %s\n' 00b9b261effce59d2d47aae2ad238c29a2a65175470f41ada7ecac439b7c1ee1 "$ARTIFACTS/efficientnet.tar.gz" | sha256sum --check
mkdir "$ARTIFACTS/deps"
tar --extract --gzip --file "$ARTIFACTS/efficientnet.tar.gz" --directory "$ARTIFACTS/deps" --strip-components=1 efficientnet_pytorch-0.7.1/efficientnet_pytorch
python3 -B code/edge_benchmark/lelan_baseline.py prepare --out "$ARTIFACTS/public"
export LOCAL_GPU_IMAGE=$(docker image inspect dustynv/nanoowl:r35.4.1 --format '{{.Id}}')
blocks_dir=$(mktemp -d)
code/edge_benchmark/run_lelan_edge.sh "$blocks_dir" fp32-a fp32 model-only
code/edge_benchmark/run_lelan_edge.sh "$blocks_dir" amp-a amp-fp16 model-only
```

Record repo revision, input and code digests, device, power profile, telemetry, run order and exact image ID before using the numbers in a report. On another host with a verified CUDA Python environment, the standalone `lelan_edge.py` CLI runs the same policy with explicit paths. Each block requires a new output directory. [Experiment procedure](../experiments/EXP_EDGE_20261211_LELAN/procedure.md)

## Generated TensorRT artifacts

In `/home/student/limo-edge-artifacts.vaDkd2GH/exports/try2`, `lelan.onnx` is the 90,320,604-byte FP32 visual-action graph at ONNX opset 16, SHA-256 `1800aa293668f50211acf41a88efa8cd8c81b1b3733d18107ff974476f02022a`. Its target-specific `lelan.fp16.plan` is 54,315,010 bytes, SHA-256 `a96727c4667b6ec8c1fc2c0f84d75ed788def1e5e6bb90e19ca1a282fe1d91d0`. Both derive from the external Mobiπ checkpoint identified above. The plan was built on Orin Nano with TensorRT 8.5.2 and CUDA 11.4. Rebuild on the intended robot, record the new digest and rerun the documented checks. Restore or regenerate the FP32 text encoder separately. The earlier opset 17 export remains in `exports/try1` for diagnosing parser compatibility. Runtime-specific generations may differ in bytes. Use output parity on fixed inputs as the behavioral check. [Build and verification commands](../experiments/EXP_EDGE_20261211_ONNX/procedure.md)

## Compact raw-prompt deployment

The original hybrid loader put the unused CLIP image tower on the GPU. The optional `clip-text-v1` path restores a torch state dictionary with only the 149 named tensors read by the pinned CLIP text encoder. Use `export_lelan_text.py` with the verified source weights; keep its versioned output manifest and the engine build metadata together. Both must identify the same source checkpoint. The runtime validates component digests, uses the original CLIP transformer, tokenizer, 77-token context and FP32 encoding, and passes the cached embedding to the separately hashed TensorRT head. It reencodes the string on change. The full-source hybrid loader is still available for the equivalence experiment.

On this robot the new eager text artifact is 253,760,503 bytes, SHA-256 `020b4a47d81ed869a183ef3b78c382da3d894fcb18da5cd4477f05223a60cafa`. The external path is the directory in the experiment artifact-location.txt followed by text-eager/clip_text_fp32.pth. With the existing 54,315,010-byte engine, both deployed model files total 308,075,513 bytes. Libraries and source are additional runtime dependencies. Reproduce from publisher assets and keep redistribution restrictions from the original manifest. The earlier CPU-traced TorchScript artifact in text/ failed a CUDA forward; the successful deployment uses the eager text-eager/ artifact. [Export checks and experiment](../experiments/EXP_HYBRID_MEMORY_002/procedure.md)
