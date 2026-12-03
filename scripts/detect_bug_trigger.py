#!/usr/bin/env python3
"""
detect_bug_trigger.py

Scans a RESTler/MINER network.testing*.txt log for the first occurrence of
a specific bug-triggering request/response pattern, and reports elapsed
time from run start (per Table 6's "time to trigger" methodology).

Usage:
    python3 detect_bug_trigger.py <engine_stdout.txt> <network_testing.txt> <bug> [output.json]

    <bug> is one of: bug3, bug4, custom (needs env TRIGGER_ENDPOINT and TRIGGER_REGEX)
    [output.json] is optional — if given, results are also written there as
    JSON (in addition to the usual stdout printout). If omitted, defaults to
    "<bug>_trigger_result.json" written next to the network log file.

Bug #3 (paper Table 5): GET /groups with both 'statistics' and
    'min_access_level' query params present, response 500.
Bug #4 (paper Table 5): GET /groups with 'per_page=0', response 500.
"""
import sys
import re
import os
import json
from datetime import datetime

TS_RE = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d+):")


def parse_ts(line):
    m = TS_RE.match(line)
    if not m:
        return None
    return datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S.%f")


def get_run_start(engine_stdout_path):
    with open(engine_stdout_path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("starttime:"):
                ts_str = line.split("starttime:", 1)[1].strip()
                # engine's own format, e.g. "2026-09-13 15:56:48.015311"
                return datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S.%f")
    return None


def matches_bug(request_line, bug):
    if bug == "custom":
        # held-out families: env TRIGGER_ENDPOINT (substring of the request line) and
        # TRIGGER_REGEX (searched in the request line); a 500 on such a request is a trigger.
        return (os.environ["TRIGGER_ENDPOINT"] in request_line
                and re.search(os.environ["TRIGGER_REGEX"], request_line) is not None)
    if "/groups" not in request_line:
        return False
    if bug == "bug3":
        return "statistics=" in request_line and "min_access_level=" in request_line
    elif bug == "bug4":
        return "per_page=0" in request_line and "/groups?" in request_line
    return False


def main():
    if len(sys.argv) not in (4, 5) or sys.argv[3] not in ("bug3", "bug4", "custom"):
        print(__doc__)
        sys.exit(1)

    engine_stdout_path, network_log_path, bug = sys.argv[1], sys.argv[2], sys.argv[3]
    output_path = sys.argv[4] if len(sys.argv) == 5 else None
    if output_path is None:
        output_path = os.path.join(
            os.path.dirname(os.path.abspath(network_log_path)),
            f"{bug}_trigger_result.json"
        )

    run_start = get_run_start(engine_stdout_path)
    if run_start is None:
        print("WARNING: could not find 'starttime:' in EngineStdOut.txt — "
              "falling back to the network log's first timestamp instead.")

    pending_request = None  # (timestamp, request_line)
    first_trigger_ts = None
    first_request_ts = None
    trigger_request_line = None
    trigger_response_line = None

    with open(network_log_path, encoding="utf-8", errors="replace") as f:
        for line in f:
            ts = parse_ts(line)
            if ts is None:
                continue
            if first_request_ts is None:
                first_request_ts = ts

            if "Sending: '" in line:
                pending_request = (ts, line)
            elif "Received: '" in line and pending_request is not None:
                req_ts, req_line = pending_request
                status_match = re.search(r"Received: 'HTTP/1\.\d\s+(\d{3})", line)
                if status_match:
                    status = int(status_match.group(1))
                    if status == 500 and matches_bug(req_line, bug) and first_trigger_ts is None:
                        first_trigger_ts = ts
                        trigger_request_line = req_line.strip()
                        trigger_response_line = line.strip()
                        print(f"BUG TRIGGERED at {ts}")
                        print(f"  Request:  {trigger_request_line[:200]}")
                        print(f"  Response: {trigger_response_line[:200]}")
                pending_request = None

    t0 = run_start or first_request_ts
    result = {
        "bug": bug,
        "network_log": os.path.abspath(network_log_path),
        "engine_stdout": os.path.abspath(engine_stdout_path),
        "run_start_source": "EngineStdOut.txt starttime" if run_start else "first log timestamp (fallback)",
    }

    if t0 is None:
        print("Could not determine a start time at all — no timestamps found.")
        result["error"] = "no timestamps found in network log"
        with open(output_path, "w") as f:
            json.dump(result, f, indent=2, default=str)
        print(f"\nWrote result (with error) to {output_path}")
        sys.exit(1)

    result["run_start"] = str(t0)

    if first_trigger_ts is None:
        print(f"\nResult: NOT TRIGGERED within this log's coverage.")
        print(f"Run start: {t0}")
        result["triggered"] = False
        result["elapsed_seconds"] = None
        result["elapsed_minutes"] = None
    else:
        elapsed = (first_trigger_ts - t0).total_seconds()
        print(f"\nResult: TRIGGERED")
        print(f"Run start:     {t0}")
        print(f"Trigger time:  {first_trigger_ts}")
        print(f"Elapsed:       {elapsed:.1f} seconds ({elapsed/60:.2f} minutes)")
        result["triggered"] = True
        result["trigger_timestamp"] = str(first_trigger_ts)
        result["elapsed_seconds"] = round(elapsed, 1)
        result["elapsed_minutes"] = round(elapsed / 60, 2)
        result["trigger_request"] = trigger_request_line
        result["trigger_response"] = trigger_response_line

    with open(output_path, "w") as f:
        json.dump(result, f, indent=2, default=str)
    print(f"\nWrote result to {output_path}")


if __name__ == "__main__":
    main()
