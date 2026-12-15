# Import a recorded ROS 2 mission

Use one continuous MCAP file and one run ID per invocation. Install the optional decoder in a workstation virtual environment from the repository root.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install mcap-ros2-support==0.7.0
.venv/bin/python -m unittest discover -s testing/evaluation -p test_mcap_import.py -v
```

Record before issuing the command and through the observed end of the trial. Include the issue #33 topics `/mission/state`, `/safety/intervention`, `/tf` and `/user/distance`. Also record `/mission/target_class` for speech accuracy. The importer supports CDR-encoded ROS 2 String messages with embedded `ros2msg` schema definitions. Keep the MCAP on shared storage.

## Annotate and score

Make an annotations CSV with the exact event header below. Times are seconds relative to the **earliest recorded message on any topic** in that file. Use the recorder's log-time timeline for annotations. Mark the instant the operator issues the instruction and the observed end of the trial. Use `ARRIVED`, `FAILED`, `TIMEOUT` or `ABORTED` as the terminal outcome. These example times illustrate the format.

```csv
run_id,time_s,event,value
bottle-a,2.1,trial_start,
bottle-a,48.5,trial_end,ARRIVED
```

From the repository root, extract the recorded events, then score them against the matching run sheet.

```sh
.venv/bin/python testing/evaluation/mcap_events.py trial.mcap \
  --run-id bottle-a --annotations annotations.csv > events.csv
.venv/bin/python testing/evaluation/compute_metrics.py run_sheet.csv events.csv
```

The importer uses the first emitted target class, the first entry to `SEARCH`, and the timestamp of entry to `LOCALIZE` on a search attempt that goes on to `RETURN`. A retry through `SEARCH` discards the previous candidate. Each recorded `/safety/intervention` contributes one event with its JSON `reason`. If multiple distinct target classes appear, annotate the accepted command after reviewing the trial. A manual `command`, `search_start`, `search_found` or `search_exhausted` takes precedence over that automatic result. Review and add `search_exhausted` when independent evidence confirms that search visited its final point. A terminal `FAILED` state can also mean a blocked route.

For keep-up trials, annotate the observed follower-loss and physical base-stop times in the same CSV. Use the synchronized distance and motion records and the trial observer as described in [the protocol](PROTOCOL.md). Record measured coordinates, collisions, takeovers and the safety logger completeness flag on the run sheet. To score multiple trials together, combine their extracted CSV rows under one header, retaining each run ID.
