"""Combine ROS 2 MCAP observations and trial annotations for compute_metrics.py."""

import argparse
import csv
import json
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

from compute_metrics import EVENT_FIELDS, EVENTS, ONCE, SEARCH_OUTCOMES, rows

STATE = "/mission/state"
TARGET = "/mission/target_class"
SAFETY = "/safety/intervention"
TOPICS = (STATE, TARGET, SAFETY)
NANOSECONDS = 10 ** 9


def read_annotations(path, run_id):
    events = []
    for row in rows(path, EVENT_FIELDS):
        if row["run_id"] != run_id or row["event"] not in EVENTS:
            raise ValueError("unexpected annotation run_id or event: {}".format(row))
        try:
            t = Decimal(row["time_s"])
        except InvalidOperation as error:
            raise ValueError("invalid annotation timestamp") from error
        if not t.is_finite() or not 0 <= t <= Decimal(2 ** 64 - 1) / NANOSECONDS:
            raise ValueError("annotation timestamp is outside MCAP clock range")
        ns = t * NANOSECONDS
        if ns != ns.to_integral_value():
            raise ValueError("annotation precision exceeds nanoseconds")
        events.append((int(ns), row["event"], row["value"]))
    for label in ("trial_start", "trial_end"):
        if sum(kind == label for _, kind, _ in events) != 1:
            raise ValueError("supply exactly one {} annotation".format(label))
    start = next(t for t, k, _ in events if k == "trial_start")
    end = next(t for t, k, _ in events if k == "trial_end")
    if end <= start or any(t < start or t > end for t, _, _ in events):
        raise ValueError("trial boundaries must enclose all annotations")
    return events, start, end


def extract(path, run_id, annotation_file):
    from mcap.reader import make_reader
    from mcap_ros2.decoder import DecoderFactory

    annotations, start, end = read_annotations(annotation_file, run_id)
    overrides = {kind for _, kind, _ in annotations if kind in ONCE}
    annotated_outcomes = [kind for _, kind, _ in annotations if kind in SEARCH_OUTCOMES]
    if len(annotated_outcomes) > 1:
        raise ValueError("supply at most one annotated search outcome")
    if annotated_outcomes:
        overrides.update(SEARCH_OUTCOMES)
    evidence = []
    commands = {}
    first_search = pending_localize = found = None
    with path.open("rb") as stream:
        reader = make_reader(stream, decoder_factories=[DecoderFactory()], validate_crcs=True)
        summary = reader.get_summary()
        if summary and summary.statistics and summary.statistics.message_count:
            origin = summary.statistics.message_start_time
        else:
            first = next(reader.iter_messages(), None)
            if first is None:
                raise ValueError("MCAP has no messages")
            origin = first[2].log_time
        observed = False
        for schema, channel, record, message in reader.iter_decoded_messages(
            topics=TOPICS, start_time=origin + start, end_time=origin + end + 1
        ):
            observed = True
            if schema is None or schema.name not in ("std_msgs/msg/String", "std_msgs/String"):
                raise ValueError("expected std_msgs/String on " + channel.topic)
            value = message.data.strip()
            t = record.log_time - origin
            if channel.topic == TARGET and value:
                commands.setdefault(value, t)
            elif channel.topic == STATE:
                if value == "SEARCH":
                    if first_search is None:
                        first_search = t
                    pending_localize = None
                elif value == "LOCALIZE" and pending_localize is None and first_search is not None:
                    pending_localize = t
                elif value == "RETURN" and found is None:
                    found = pending_localize
                elif value == "FAILED":
                    pending_localize = None
            elif channel.topic == SAFETY:
                payload = json.loads(value)
                if not isinstance(payload, dict) or not isinstance(payload.get("reason"), str):
                    raise ValueError("expected /safety/intervention JSON with a reason string")
                evidence.append((t, "intervention", payload["reason"]))
        if not observed:
            raise ValueError("no mission, target class or safety messages within the trial")
    if "command" not in overrides:
        if len(commands) > 1:
            raise ValueError("multiple target classes in this trial: annotate the accepted command")
        evidence.extend((t, "command", value) for value, t in commands.items())
    if first_search is not None and "search_start" not in overrides:
        evidence.append((first_search, "search_start", ""))
    if found is not None and "search_found" not in overrides:
        evidence.append((found, "search_found", ""))

    # Order simultaneous markers so both trial boundaries enclose observations.
    result = sorted(annotations + evidence, key=lambda e: (e[0], e[1] != "trial_start", e[1] == "trial_end"))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mcap", type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--annotations", type=Path, required=True)
    args = parser.parse_args()
    try:
        from mcap.exceptions import McapError
    except ImportError:
        parser.exit(2, "Install the optional mcap-ros2-support package (see MCAP.md).\n")
    try:
        events = extract(args.mcap, args.run_id, args.annotations)
    except (ValueError, OSError, ImportError, csv.Error, McapError) as error:
        parser.exit(2, "MCAP import failed: {}\n".format(error))
    writer = csv.writer(sys.stdout)
    writer.writerow(EVENT_FIELDS)
    for t, kind, value in events:
        seconds, fraction = divmod(t, NANOSECONDS)
        writer.writerow((args.run_id, "{}.{:09d}".format(seconds, fraction), kind, value))


if __name__ == "__main__":
    main()
