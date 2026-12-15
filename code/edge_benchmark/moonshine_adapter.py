"""Offline utterance-level inference with a local Moonshine Streaming checkpoint."""

import wave

import numpy as np


def read_waveform(path):
    try:
        with wave.open(str(path), "rb") as audio:
            if (audio.getframerate(), audio.getnchannels(), audio.getsampwidth()) != (16000, 1, 2):
                raise ValueError("{}: expected 16 kHz, mono, signed PCM16 WAV".format(path))
            frames = audio.getnframes()
            data = audio.readframes(frames)
    except (wave.Error, EOFError) as error:
        raise ValueError("{}: invalid PCM WAV".format(path)) from error
    if not frames or len(data) != 2 * frames:
        raise ValueError("{}: empty or truncated WAV".format(path))
    return np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768.0


class MoonshineAdapter:
    extensions = (".wav",)

    def __init__(self, model, device, scope, fp16):
        import torch
        from transformers import AutoProcessor, MoonshineStreamingForConditionalGeneration

        if not model.is_dir():
            raise ValueError("--model must point to a local Moonshine checkpoint directory")
        self.device = torch.device(device)
        if fp16 and self.device.type != "cuda":
            raise ValueError("the FP16 adapter requires a CUDA device")
        self.dtype = torch.float16 if fp16 else torch.float32
        self.torch = torch
        self.scope = scope
        self.processor = AutoProcessor.from_pretrained(model, local_files_only=True)
        self.model = MoonshineStreamingForConditionalGeneration.from_pretrained(
            model, local_files_only=True
        ).to(device=self.device, dtype=self.dtype).eval()

    def encode(self, waveform):
        batch = self.processor(audio=waveform, sampling_rate=16000, return_tensors="pt")
        return {
            key: value.to(self.device, dtype=self.dtype if value.is_floating_point() else value.dtype)
            for key, value in batch.items()
        }

    def prepare(self, path):
        waveform = read_waveform(path)
        return self.encode(waveform) if self.scope == "model-only" else waveform

    def predict(self, sample):
        with self.torch.inference_mode():
            inputs = sample if self.scope == "model-only" else self.encode(sample)
            ids = self.model.generate(**inputs, do_sample=False, num_beams=1, max_new_tokens=100)
        if self.scope == "model-only":
            return ids
        return self.processor.decode(ids[0].tolist(), skip_special_tokens=True)

    def synchronize(self):
        if self.device.type == "cuda":
            self.torch.cuda.synchronize(self.device)


def create_adapter(*, model, device, scope):
    return MoonshineAdapter(model, device, scope, fp16=False)


def create_fp16_adapter(*, model, device, scope):
    return MoonshineAdapter(model, device, scope, fp16=True)
