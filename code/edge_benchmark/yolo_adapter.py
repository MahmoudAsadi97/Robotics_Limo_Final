"""Batch-one YOLO detection adapter for bench.py (local Ultralytics weights)."""
from pathlib import Path


class YoloDetection:
    extensions = (".jpg", ".jpeg", ".png", ".bmp")

    def __init__(self, *, model: Path, device: str, scope: str):
        from ultralytics import YOLO
        from ultralytics.data.augment import LetterBox
        import torch

        if not model.is_file() or model.suffix.lower() not in {".pt", ".engine"}:
            raise ValueError("specify a local .pt checkpoint or .engine detector")
        self.device = torch.device("cuda:" + device if device.isdigit() else device)
        if self.device.type not in {"cpu", "cuda"}:
            raise ValueError("--device must identify a CPU or CUDA device")
        if self.device.type == "cuda" and not torch.cuda.is_available():
            raise ValueError("CUDA is unavailable in this PyTorch installation")
        if model.suffix == ".engine":
            if scope == "model-only" or self.device.type != "cuda":
                raise ValueError("TensorRT engines require end-to-end scope and CUDA")
        self.detector = YOLO(str(model), task="detect")
        if self.detector.task != "detect":
            raise ValueError("use a detection checkpoint")
        self.scope = scope
        self.torch = torch
        if scope == "model-only":
            self.network = self.detector.model.to(self.device).float().eval()
            self.network.fuse(verbose=False)
            self.resize = LetterBox(new_shape=(640, 640), auto=False)

    def prepare(self, path: Path):
        import cv2

        image = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError("unreadable image: {}".format(path))
        if self.scope == "end-to-end":
            return image
        image = self.resize(image=image)
        # OpenCV returns BGR. The network consumes batch-one RGB CHW in [0,1].
        rgb = image[:, :, ::-1].transpose(2, 0, 1).copy()
        return self.torch.from_numpy(rgb).to(self.device).float().div_(255).unsqueeze(0)

    def predict(self, sample):
        if self.scope == "model-only":
            with self.torch.inference_mode():
                return self.network(sample)
        result = self.detector.predict(
            sample, device=str(self.device), imgsz=640, rect=False, conf=0.5,
            batch=1, verbose=False, save=False,
        )[0]
        return result.boxes.data.cpu().numpy()

    def synchronize(self):
        if self.device.type == "cuda":
            self.torch.cuda.synchronize(self.device)


load = YoloDetection
