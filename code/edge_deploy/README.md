# Jetson first-access checklist

Use this inventory for issue [#26](https://github.com/mahmoud-oscar-tofa/limo_nav/issues/26). Run it from the repository root with the Python interpreter you will use for inference. It works on Linux workstations and Jetson images with Python 3.8 or later.

1. **Capture the factory image.** Source the robot's installed ROS 2 setup file, then run the following command and save its JSON with the run logs. It queries installed packages and the active power mode. A null value means the probe found no value. A Jetson can have L4T installed without the JetPack metapackage.

   ```bash
   python3 code/edge_deploy/preflight.py > inventory-before.json
   ```

2. **Choose the Jetson software versions.** Use the observed L4T, Python, CUDA and TensorRT versions to select an NVIDIA-supported PyTorch wheel and compatible torchvision release. Create the project venv using the system ROS interpreter with `--system-site-packages` so it can import `rclpy`. Record the installed versions and wheel source when the combination has been validated. [NVIDIA PyTorch for Jetson](https://docs.nvidia.com/deeplearning/frameworks/install-pytorch-jetson-platform-release-notes/pytorch-jetson-rel.html)

3. **Check the active environment.** Activate the project venv and run these checks. The CUDA probe allocates a tensor on the GPU, evaluates its square, and copies back the result. It exits with code 1 if the calculation cannot complete.

   ```bash
   python -c "import rclpy, tensorrt; print(tensorrt.__version__)"
   python code/edge_deploy/preflight.py --check-cuda > inventory-ready.json
   ```

4. **Record conditions for the first benchmark.** Confirm the power mode from `nvpmodel -q`. When the report shows `query_failed`, run the same query with the robot operator's permissions and save the output. Check clock settings with `jetson_clocks --show` and record cooling, mode and clocks for comparable runs. Check `ros2 topic list -t` after sensor bring-up for the actual image, scan and odometry topics.
5. **Validate the model handoff.** For the GitHub workflow, run a YOLO26 prediction on a fixed local test image and Moonshine on a known 16 kHz mono WAV. Record the model revision, expected target or transcript, observed output and device. These checks and the captured environment establish the pins for a reproducible installation on this image.

To exercise just the inventory on a development workstation, use step 1. Its RAM field is total system memory visible to Linux. Runtime memory measurements belong to the inference benchmark.

## Inspect the current robot

Run `bash PROJECT_RECOVERY/scripts/inspect_environment.sh NEW_DIRECTORY` to capture host, Docker image and sensor-device metadata. Each run creates a fresh directory. The inventory includes command exit codes for missing utilities and permission failures. For a CUDA driver check independent of PyTorch, run `python3 code/edge_deploy/preflight.py --check-driver`. An NVPM permission error alongside a mode label marks the power query as partial. The [environment audit](../../PROJECT_RECOVERY/ENVIRONMENT_AUDIT.md) records the first host observations and the separate ROS graph discovery procedure.
