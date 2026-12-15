# EXP_COMPOSE_048 · Jetson session manager · 14 December 2026

Mahmoud, edge deployment and evaluation, with Codex assistance. Base 4a99c68 on Mahmoud_Dev plus this change. LM-003520, arm64, Docker, host Foxy dashboard and containerized Jazzy sensors. The standing stationary authorization covers the bounded observations. The chassis port was idle and is absent from the Compose device mappings. No commanded-mode driver or physical navigation was started.

## Run on the Jetson

Use the prepared checkout at /home/student/limo-compose.vT20m9hc/project. Forward local port 8767 over SSH and open http://127.0.0.1:8767/. Keep the first terminal open.

```bash
./limo.sh start --target "black box" --seconds 300
```

From another terminal in the same directory use these independently.

```bash
./limo.sh status
./limo.sh logs
./limo.sh stop
```

Stop ends the viewer or test only. Ctrl+C in the log follower closes only that follower. Each run owns a private file under ~/.local/state/limo-nav with latest.log pointing to the newest one. Save the path printed at startup before running another test. The file combines timestamped service stdout and stderr, host, revision, errors and exit status. Stationary runs include device checks and a detector frame count. The dashboard still retains separate raw detection records locally for evaluation. Keep logs private.

## Restore and diagnose

Use the existing pinned image IDs in testing/integration/compose_service.sh and the local NanoOWL cache and engine required by box_gpu.sh. Use Docker Compose v2 or, in a fresh private parent directory on this Jetson, extract the Ubuntu package alongside the checkout without installing it globally.

```bash
mkdir ../compose-bin
(cd ../compose-bin && apt-get download docker-compose-v2 && dpkg-deb -x docker-compose-v2_*.deb .)
```

Tested package 2.27.1+ds1-0ubuntu1~20.04.1 arm64, SHA256 404e88c03f8b4f21508bcba420f5212a156481783e1d17bbbdabbf1b2460bd38. Run through limo.sh so the host checks ownership, robot identity and sensor availability before Compose starts each service. Only one session runs per user. Recheck hardware profiles and local assets on another robot. Pass --stack with its prepared overlay for safety-test and inspect.

- `./limo.sh check` reports live course readiness on domain 93. It cannot start missing services.
- `./limo.sh inspect` inspects the navigation launch arguments offline.
- `./limo.sh safety-test` uses domain 96, synthetic scans and a virtual serial port. The guard limit was 0.10 m/s, watchdog zero arrived after 0.545 s and the collision test held 12 zero packets. Two Python nodes printed KeyboardInterrupt on teardown. The monitor exited cleanly.
- `./limo.sh rehearse --target "black box" --layout corner` uses isolated ROS actions on domain 97. Four idealized goals ended at the origin with zero physical commands. This uses synthetic poses and sensors.
- `./limo.sh demo` displays a synthetic search on the dashboard.

## Observations and limits

The initial GPU isolation check rejected the default hostname. Setting lelan-report-only restored the worker. A 60 s stationary start on port 18789 (project limo-7530a156d9bb) processed 263 frames. A /state sample showed vision age 182 ms, scan age 172 ms and 256 points. Device checks passed before and after. The combined log recorded a scanner checksum error, camera property 2035 failure, SDK file logging error and redundant camera removal. Moved the camera working directory to /tmp and left removal to Compose. No detection accuracy or braking claim follows from these observations.

Physical deployment remains open. The read-only domain 94 dashboard does not supply the domain 93 mission graph. Next integrate the commissioned chassis and wheel odometry, calibrated transforms, registered observations, online SLAM, Nav2 and stop supervision under one live lifecycle. Measure downstream command-loss behavior in a separately supervised procedure before any autonomous trial. Keep the software tests separate from physical evidence.

Repeat limo-44f39188f9fa processed 57 frames before an explicit ./limo.sh stop. A concurrent start was rejected. All four containers exited, release checks passed and the private mode 0600 log recorded exit 0. The SDK file and redundant removal errors did not recur. Camera setting and scanner checksum errors recurred while data continued. The integration directory passed 72 tests under host Foxy using python3 -B -m unittest discover. Shell syntax checks passed.
