# Benchmark Moonshine speech recognition

Use a local Hugging Face checkpoint directory containing the Moonshine Streaming weights, processor and tokenizer. Supply a directory of 16 kHz mono signed PCM16 WAV clips. Use the same clips for every configuration, including the same leading and trailing silence.

The adapter requires NumPy, PyTorch and a Transformers release providing `MoonshineStreamingForConditionalGeneration`. Select a PyTorch build for the installed JetPack and a compatible Transformers release for that interpreter. The workstation smoke test used Python 3.12, Transformers 5.27.0 and PyTorch 2.6.0+cpu. [Transformers Moonshine Streaming documentation](https://huggingface.co/docs/transformers/model_doc/moonshine_streaming)

From the repository root, benchmark FP32 utterance transcription with the local processor:

```bash
python code/edge_benchmark/bench.py --kind moonshine \
  --adapter moonshine_adapter:create_adapter \
  --model /data/checkpoints/moonshine-streaming-tiny --inputs /data/speech/wav \
  --config moonshine_fp32 --scope end-to-end --device cpu \
  --runs 200 --warmup 20 --output results/moonshine.csv
```

For the Jetson FP32 baseline use `--device cuda:0`. For the FP16 comparison use the same device, WAVs and timing settings with `--adapter moonshine_adapter:create_fp16_adapter --config moonshine_fp16`. Record the hardware, power mode and model revision with each comparison.

| Scope | Timed work |
| --- | --- |
| `model-only` | Greedy token generation from preprocessed input tensors already on the selected device. |
| `end-to-end` | Audio processor, device transfer, token generation, transfer back and text decoding. The runner loads the WAVs into memory before timing. |

Each prediction processes a complete utterance, using greedy decoding capped at 100 new tokens. Hz describes completed utterances per second on this clip set. Evaluate transcript and target-class accuracy separately on the labeled recordings. Microphone capture, voice activity detection and first-token latency require a live or incremental test.

The CPU integration check used an initialized one-layer Moonshine Streaming checkpoint, its local processor, and a synthetic WAV to exercise both timing scopes through the CLI. Pretrained transcription accuracy and Jetson FP16 performance require the released checkpoint and representative recordings.
