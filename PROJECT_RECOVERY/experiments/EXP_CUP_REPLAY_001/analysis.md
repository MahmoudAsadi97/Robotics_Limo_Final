# Archived cup placement, replayed on limo003367

One CPUExecutionProvider pass through the archived YOLO26n ONNX at confidence ≥0.5 on all eight labeled JPEGs, no current sensor acquisition. Seven frames were labeled with a visible cup and one with absence. One of seven visible cups was detected in its labeled third, and the sole absent case produced no cup. The successful final centered example had confidence 0.82357. Overall 2/8 bearing-or-absence matches. JSON preserves every outcome, model hash and input hashes. Repeated centered views from a single historical session limit generalization. These results identify a concrete failure case for using this detector as the only target-presence gate. They cannot score learned policy actions or physical arrivals.

To reproduce, restore the historical files with the inventory tool, set REF_TREE to the extracted Labo_ROS_Mahmoud_Tofa_Oscar directory and use an isolated Python environment containing ONNX Runtime 1.16.3, NumPy 1.24.4 and OpenCV (4.2.0 on host). Save output under a fresh experiment ID.

```bash
python3 testing/evaluation/replay_stationary.py "$REF_TREE/saved_image_test/detector.onnx" \
  "$REF_TREE/Mahmoud_Files/limo_nav/results"
```

Preprocessing and highest-scoring-class bearing calculation were reviewed and adapted from the archived stationary scorer. Inputs use RGB letterboxing to 320×320. Full-frame confidence and bbox center quantized into thirds replicate the archived convention. Multiple same-class instances and physically moving targets are outside this evidence.
