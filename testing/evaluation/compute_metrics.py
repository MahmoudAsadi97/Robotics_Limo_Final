"""Score normalized LIMO-NAV trial records. See PROTOCOL.md for event definitions."""

import argparse
import csv
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path


SHEET_FIELDS = (
    "run_id config scenario expected_class start_x start_y return_x return_y "
    "object_x object_y estimated_x estimated_y stop_x stop_y guide_completed "
    "collision takeover safety_log_complete"
).split()
EVENT_FIELDS = ["run_id", "time_s", "event", "value"]
SEARCH_OUTCOMES = {"search_found", "search_exhausted", "search_aborted"}
ONCE = {"trial_start", "command", "search_start", "trial_end"} | SEARCH_OUTCOMES
EVENTS = ONCE | {"follower_lost", "robot_stopped", "intervention"}


def rows(path, fields):
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != fields:
            raise ValueError("{}: expected header {}".format(path, ",".join(fields)))
        for row in reader:
            if None in row or None in row.values():
                raise ValueError("{} line {}: wrong column count".format(path, reader.line_num))
            yield {key: value.strip() for key, value in row.items()}


def number(text):
    if not text:
        return None
    result = float(text)
    if not math.isfinite(result):
        raise ValueError("expected finite number, got {!r}".format(text))
    return result


def distance(row, first, second):
    coords = [number(row[point + "_" + axis]) for point in (first, second) for axis in "xy"]
    if None in coords:
        return None
    return math.hypot(coords[0] - coords[2], coords[1] - coords[3])


def flag(row, key):
    value = row[key]
    if value not in ("0", "1", ""):
        raise ValueError("{}: expected 0, 1 or empty in {}".format(row.get("run_id") or row.get("pair_id"), key))
    return value == "1" if value else None


def all_known_true(values):
    if False in values:
        return False
    return None if None in values else True


def summarize_run(row, events):
    run_id = row["run_id"]
    single = {}
    keep_up_delays = []
    lost_at = None
    interventions = 0
    for time, kind, value in events:
        if kind in ONCE:
            if kind in single:
                raise ValueError("{}: duplicate {}".format(run_id, kind))
            single[kind] = (time, value)
        elif kind == "intervention":
            interventions += 1
        elif kind == "follower_lost":
            if lost_at is not None:
                keep_up_delays.append(None)
            lost_at = time
        elif kind == "robot_stopped":
            if lost_at is None:
                raise ValueError("{}: stop without follower_lost".format(run_id))
            keep_up_delays.append(time - lost_at)
            lost_at = None
    if lost_at is not None:
        keep_up_delays.append(None)
    if events[0][1] != "trial_start" or events[-1][1] != "trial_end":
        raise ValueError("{}: trial_start and trial_end must bound every trial".format(run_id))
    terminal = single["trial_end"][1]
    if terminal not in {"ARRIVED", "FAILED", "ABORTED", "TIMEOUT"}:
        raise ValueError("{}: invalid trial_end value".format(run_id))
    outcomes = [single[k] for k in SEARCH_OUTCOMES if k in single]
    if len(outcomes) > 1:
        raise ValueError("{}: conflicting search outcomes".format(run_id))
    outcome = outcomes[0] if outcomes else None
    search_time = None
    if outcome is not None:
        start = single.get("search_start")
        if start is None or start[0] > outcome[0]:
            raise ValueError("{}: outcome requires preceding search_start".format(run_id))
        search_time = outcome[0] - start[0]

    present = row["scenario"] != "absent"
    command_ok = single["command"][1] == row["expected_class"] if "command" in single else None
    expected_outcome = "search_found" if present else "search_exhausted"
    search_ok = expected_outcome in single if outcome else None
    returned = distance(row, "start", "return")
    final = distance(row, "object", "stop")
    localized = distance(row, "object", "estimated")
    collision = flag(row, "collision")
    takeover = flag(row, "takeover")
    guided = flag(row, "guide_completed")
    complete_safety = flag(row, "safety_log_complete")
    guide_ok = all_known_true((
        terminal == "ARRIVED", guided, final <= 0.5 if final is not None else None,
        None if collision is None else not collision, None if takeover is None else not takeover,
    )) if present else None
    absence_ok = all_known_true((
        command_ok, search_ok, terminal == "FAILED", returned <= 0.3 if returned is not None else None,
        None if collision is None else not collision, None if takeover is None else not takeover,
    )) if not present else None
    return {
        "absent_mission_success": absence_ok, "run_id": run_id, "config": row["config"], "scenario": row["scenario"],
        "trial_end": terminal, "command_success": command_ok, "search_success": search_ok,
        "search_time_s": search_time, "localization_error_m": localized if present else None,
        "return_error_m": returned, "guide_success": guide_ok,
        "final_distance_m": final if present else None, "keep_up_stop_times_s": keep_up_delays,
        "interventions": interventions if complete_safety else None,
        "mission_time_s": single["trial_end"][0] - single["trial_start"][0],
        "collision": collision, "takeover": takeover,
    }


def rates(values):
    observed = [v for v in values if v is not None]
    n = len(observed)
    k = sum(observed)
    interval = None
    if n:
        p = k / n
        z = 1.959963984540054
        denom = 1 + z*z/n
        center = (p + z*z/(2*n)) / denom
        margin = z * math.sqrt(p*(1-p)/n + z*z/(4*n*n)) / denom
        interval = [max(0.0, center-margin), min(1.0, center+margin)]
    return dict(passed=k, observed=n, missing=len(values)-n, rate=k/n if n else None,
                wilson95=interval)


def measurements(values):
    observed = [v for v in values if v is not None]
    return dict(observed=len(observed), missing=len(values)-len(observed),
                mean=statistics.mean(observed) if observed else None)


def aggregate(trials):
    present = [r for r in trials if r["scenario"] != "absent"]
    absent = [r for r in trials if r["scenario"] == "absent"]
    keep_up = [r for r in trials if r["scenario"] == "keep_up"]
    waits = [t for r in keep_up for t in r["keep_up_stop_times_s"]]
    result = {
        "trials": len(trials),
        "command_success": rates([r["command_success"] for r in trials]),
        "present_search_success": rates([r["search_success"] for r in present]),
        "absent_correct_exhaustion": rates([r["search_success"] for r in absent]),
        "absent_mission_success": rates([r["absent_mission_success"] for r in absent]),
        "guide_success": rates([r["guide_success"] for r in present]),
        "keep_up_stop_time_s": measurements(waits),
        "keep_up_stops_within_2s": rates([t <= 2 if t is not None else None for t in waits]),
        "keep_up_expected_episodes": 2 * len(keep_up),
        "keep_up_logged_episodes": len(waits),
    }
    for key in ("localization_error_m", "final_distance_m", "return_error_m",
                "search_time_s", "interventions", "mission_time_s"):
        population = present if key in ("localization_error_m", "final_distance_m") else trials
        result[key] = measurements([r[key] for r in population])
    return result


def report(sheet, event_file):
    trials = {}
    for row in rows(sheet, SHEET_FIELDS):
        key = row["run_id"]
        if not key or key in trials or not row["config"] or not row["expected_class"]:
            raise ValueError("require unique run_id and nonempty config and expected_class: " + key)
        if row["scenario"] not in ("full", "keep_up", "absent"):
            raise ValueError("{}: invalid scenario".format(key))
        trials[key] = row
    events = defaultdict(list)
    for row in rows(event_file, EVENT_FIELDS):
        key, kind = row["run_id"], row["event"]
        if key not in trials or kind not in EVENTS:
            raise ValueError("unrecognized run or event: {} {}".format(key, kind))
        time = number(row["time_s"])
        if time is None or time < 0 or (events[key] and time < events[key][-1][0]):
            raise ValueError("{}: timestamps must be nonnegative and nondecreasing".format(key))
        events[key].append((time, kind, row["value"]))
    if not events:
        raise ValueError("event file contains no recorded trials")
    results = [summarize_run(row, events[key]) for key, row in trials.items() if key in events]
    by_config = defaultdict(list)
    for result in results:
        by_config[result["config"]].append(result)
    return {"runs": results, "by_config": {k: aggregate(v) for k, v in by_config.items()},
            "pending_run_ids": [key for key in trials if key not in events]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_sheet", type=Path)
    parser.add_argument("events", type=Path)
    args = parser.parse_args()
    try:
        result = report(args.run_sheet, args.events)
        json.dump(result, sys.stdout, indent=2, allow_nan=False)
        print()
    except (ValueError, OSError, csv.Error) as exc:
        parser.exit(2, "Evaluation error: {}\n".format(exc))


if __name__ == "__main__":
    main()
