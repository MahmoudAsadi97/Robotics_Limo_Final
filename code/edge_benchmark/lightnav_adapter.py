"""Time one local VLN waypoint prediction from a predecoded approach clip."""
import math


class LightNav:
    extensions = (".mp4", ".avi", ".mov", ".mkv")

    def __init__(self, *, model, device, scope):
        if scope != "end-to-end":
            raise ValueError("the LightNav clip adapter supports --scope end-to-end")
        if not model.is_dir():
            raise ValueError("--model must point to a complete local LightNav checkpoint directory")
        import torch
        from lightnav.tracking import build_tracking_agent

        self.torch = torch
        self.device = torch.device(device)
        if self.device.type not in {"cpu", "cuda"}:
            raise ValueError("use a CPU or CUDA device for LightNav")
        if self.device.type == "cuda" and not torch.cuda.is_available():
            raise ValueError("the requested CUDA device is unavailable")
        self.agent = build_tracking_agent(
            model_path=str(model), device=str(self.device), backend="hf", task_key="vlnce",
        )

    def prepare(self, path):
        import cv2

        target = path.parent.name.replace("_", " ").strip()
        if not target:
            raise ValueError("place each clip in a target-class subdirectory")
        capture = cv2.VideoCapture(str(path))
        frames = []
        try:
            fps = capture.get(cv2.CAP_PROP_FPS)
            if not math.isfinite(fps) or fps <= 0:
                raise ValueError("clip needs a readable frame rate: {}".format(path))
            # Match lightnav-predict --fps 4 (nearest integer frame stride).
            stride = max(1, round(fps / 4))
            index = 0
            while True:
                ok, image = capture.read()
                if not ok:
                    break
                if index % stride == 0:
                    frames.append(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
                index += 1
        finally:
            capture.release()
        if not frames:
            raise ValueError("no readable video frames: {}".format(path))
        return "Go to the {} in front and stop.".format(target), frames

    def predict(self, sample):
        import numpy as np

        instruction, frames = sample
        self.agent.reset(instruction=instruction)
        for frame in frames:
            self.agent.observe(frame)
        waypoints, _, _ = self.agent.predict_waypoints(instruction, task_type="vlnce_traj")
        waypoints = np.asarray(waypoints)
        if waypoints.shape != (10, 3) or not np.isfinite(waypoints).all():
            raise ValueError("LightNav-0 must return ten finite (x, y, yaw) waypoints")
        return waypoints

    def synchronize(self):
        if self.device.type == "cuda":
            self.torch.cuda.synchronize(self.device)


load = LightNav
