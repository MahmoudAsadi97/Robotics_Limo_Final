# Operator hallway observation · 14 December 2026

Mahmoud ran the [032 stationary monitor](../EXP_HALLWAY_032/procedure.md) for a requested 600 seconds on limo003520, starting at 18:30:23.819 China time on 934d5b6. He supplied a screenshot at 6:58 remaining. Codex analyzed a fixed portion of his ongoing log for Person B in a separate checkout. The operator ran the hardware under stationary authority. The saved precheck passed the host, device, ownership, controller, service and Git checks. This analysis involved no sensor launch or motion command. It does not certify end-of-session release.

The operator image shows a rectangle on the visible dark box at a score of 0.368, camera surface range 3.83 m, 79 ms worker round trip and 275 ms frame age. The scan had 309 valid returns and was 199 ms old. The dashboard warns at 250 ms frame age. It estimates age from the acquisition timestamp through the server state request. The worker timer covers only the request and response. These readings cannot attribute the extra time to any specific stage. The scanner image does not establish which surface is the box.

## Retrospective comparison

The displayed timer, score, position and latency agree with the record at 181.52 seconds. Its strongest match scored 0.3684 and a separate left region scored 0.2125. Use the first region as a fixed reference for the 150–210 s interval. [Analysis script](measure.py) compares overlap after the dashboard's suppression, requiring intersection over union of at least 0.5. Counts in [results](results.json) use separate tests for any overlapping candidate and any candidate elsewhere. One frame can count in both columns. They include all processed samples, more than the browser may display.

At 0.31 the reference region appeared in 291/448 samples. At 0.30 it appeared in 326/448, with no other regions at either cutoff. At 0.25 it appeared in 413/448 with other regions in 7 samples. No independently labeled negatives, tape distances or repeated trials were supplied. This is display stability for one view. It establishes neither accuracy nor a navigation threshold. Next compare a labeled removal and replacement while keeping the camera fixed. Physical navigation and the learned policy remain unevaluated here.

## Reproduce

On the original Jetson use the private session directory. The complete window digest excludes the model line and covers the selected raw JSON lines including newlines. No pixels or raw log enter Git.

```bash
e=PROJECT_RECOVERY/experiments/EXP_HALLWAY_033
python3 -B "$e/measure.py" ~/limo-hallway-3517xpkx | cmp - "$e/results.json"
source /opt/ros/foxy/setup.bash
python3 -B -m unittest discover -s testing/integration
```

The recomputation matched and 34 tests passed. In 934d5b6, raw detector rows overwrote enriched rows during log serialization. The UI had live depth, but its values cannot be reconstructed from this file. The 3.83 m value is screenshot evidence. The revised logger preserves raw rows, separate candidates with available range and bearing, and frame age at result creation before JPEG encoding. The browser age is later. This fix applies to future sessions using the updated checkout. It was tested offline. Locate the publication with `git log -1 --format=%H -- "$e/procedure.md"`.
