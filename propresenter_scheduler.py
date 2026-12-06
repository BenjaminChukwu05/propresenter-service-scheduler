#!/usr/bin/env python3
"""
ProPresenter service scheduler

Follows the PC clock and, for every segment in the order of service:
  - at the start time : sets the timer to the segment length, resets and starts it
  - 4 min before end  : shows a stage message (only for segments of 10+ min)
  - at the end time   : hides the stage message and stops the timer

Needs only Python 3.8+ (no extra packages) and ProPresenter's Network API
turned on (ProPresenter > Settings > Network > Enable Network).

Usage:
  python propresenter_scheduler.py --check             # test connection, list timers
  python propresenter_scheduler.py --dry-run           # print today's schedule only
  python propresenter_scheduler.py --port 1025         # run it (leave it open all service)

Time comes from the PC clock, so make sure Windows has the right time.
"""
import argparse
import csv
import json
import os
import sys
import time
import threading
import urllib.request
from datetime import datetime, timedelta

# ----------------------------------------------------------------------------
# SETTINGS - edit these
# ----------------------------------------------------------------------------
HOST = "127.0.0.1"          # use the ProPresenter PC's IP if running from another PC
PORT = 1025                 # ProPresenter > Settings > Network shows the real port
TIMER_NAME = "Timer"        # name of the countdown timer to drive
SCHEDULE_FILE = "schedule.csv"  # weekly schedule, kept next to this script
WARN_MINUTES = 4            # show the warning this many minutes before the end
MIN_LENGTH_FOR_WARNING = 10 # segments shorter than this get no warning
WARNING_TEXT = f"{WARN_MINUTES} MINUTES LEFT - PLEASE WRAP UP"
TIME_UP_TEXT = "TIME IS UP - PLEASE CONCLUDE"
WARNING_FLASH_SECONDS = 15  # warning flashes this long, then clears
FLASH_SECONDS = 30          # how long the TIME IS UP message flashes
FLASH_ALL_SEGMENTS = False  # True = flash at the end of every segment, not just long ones

# ----------------------------------------------------------------------------
# BUILT-IN ORDER OF SERVICE (used only if schedule.csv is missing)
# Normally you replace schedule.csv each Sunday and leave this alone.
# ("start", "end", "label")  - 24-hour times
# ----------------------------------------------------------------------------
SERVICES = {
    "First Service": [
        ("07:15", "07:30", "Sunday School"),
        ("07:30", "07:35", "Opening Prayer"),
        ("07:35", "07:50", "Praise and Worship"),
        ("07:50", "08:40", "Word"),
        ("08:40", "08:45", "Offering"),
        ("08:45", "08:48", "News"),
        ("08:48", "08:50", "First Timers"),
        ("08:50", "08:55", "Closing Prayer"),
    ],
    "Second Service": [
        ("09:00", "09:05", "Opening Prayer"),
        ("09:05", "09:20", "Praise and Worship"),
        ("09:20", "09:45", "Word (Drama)"),
        ("09:45", "10:10", "Word"),
        ("10:10", "10:15", "Offering"),
        ("10:15", "10:18", "News"),
        ("10:18", "10:20", "First Timers"),
        ("10:20", "10:25", "Closing Prayer"),
    ],
    "Third Service": [
        ("10:30", "10:45", "Sunday School"),
        ("10:45", "10:50", "Opening Prayer"),
        ("10:50", "11:05", "Praise and Worship"),
        ("11:05", "11:30", "Word (Drama)"),
        ("11:30", "11:55", "Word"),
        ("11:55", "12:00", "Offering"),
        ("12:00", "12:03", "News"),
        ("12:03", "12:05", "First Timers"),
        ("12:05", "12:10", "Closing Prayer"),
    ],
}


def load_schedule(path):
    """Read schedule.csv (columns: service,start,end,label; times 24-hour HH:MM)."""
    services = {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        for n, row in enumerate(csv.DictReader(f), start=2):
            try:
                svc = row["service"].strip()
                start, end = row["start"].strip(), row["end"].strip()
                start = datetime.strptime(start, "%H:%M").strftime("%H:%M")
                end = datetime.strptime(end, "%H:%M").strftime("%H:%M")
                if not svc or not row["label"].strip():
                    raise ValueError("service and label must not be empty")
                if end <= start:
                    raise ValueError("end must be after start")
                services.setdefault(svc, []).append((start, end, row["label"].strip()))
            except Exception as exc:
                raise SystemExit(f"Problem in {path} on line {n}: {exc}  ({row})")
    if not services:
        raise SystemExit(f"{path} has no rows.")
    ordered = sorted((start, end, svc, label)
                     for svc, rows in services.items()
                     for start, end, label in rows)
    for previous, current in zip(ordered, ordered[1:]):
        if current[0] < previous[1]:
            raise SystemExit(f"Overlapping schedule items: {previous} and {current}")
    return services


# ----------------------------------------------------------------------------
# ProPresenter API helpers
# ----------------------------------------------------------------------------
def api(method, path, body=None):
    prefix = "" if path == "/version" else "/v1"   # /version is at the root
    url = f"http://{HOST}:{PORT}{prefix}{path}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=5) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else None


def find_timer():
    for t in api("GET", "/timers"):
        if t["id"]["name"] == TIMER_NAME:
            return t
    raise RuntimeError(f'No timer named "{TIMER_NAME}" found in ProPresenter.')


def start_timer(seconds):
    t = find_timer()
    uuid = t["id"]["uuid"]
    t["countdown"] = {"duration": seconds}
    api("PUT", f"/timer/{uuid}", t)           # set the length
    api("GET", f"/timer/{uuid}/reset")        # back to full length
    api("GET", f"/timer/{uuid}/start")


def stop_timer():
    api("GET", f"/timer/{find_timer()['id']['uuid']}/stop")


def show_stage_message(text):
    api("PUT", "/stage/message", text)


def hide_stage_message():
    api("DELETE", "/stage/message")


_flash_stop = None
_flash_thread = None


def stop_flashing():
    """Cancel and join the current worker before another can write messages."""
    global _flash_stop, _flash_thread
    if _flash_thread is not None:
        _flash_stop.set()
        _flash_thread.join()
        _flash_thread = None
        _flash_stop = None


def wait_for_flashing():
    if _flash_thread is not None:
        _flash_thread.join()


def _flash_worker(text, seconds, leave_on, cancelled):
    end = time.monotonic() + seconds
    on = True
    try:
        while time.monotonic() < end and not cancelled.is_set():
            show_stage_message(text) if on else hide_stage_message()
            on = not on
            cancelled.wait(min(1, max(0, end - time.monotonic())))
    except Exception as exc:
        print("  ! flash failed:", exc)
    finally:
        try:
            if leave_on and not cancelled.is_set():
                show_stage_message(text)
            else:
                hide_stage_message()
        except Exception as exc:
            print("  ! message cleanup failed:", exc)


def flash_message(text, seconds, leave_on=False):
    """Only one worker may control the stage message at a time."""
    global _flash_stop, _flash_thread
    stop_flashing()
    _flash_stop = threading.Event()
    _flash_thread = threading.Thread(
        target=_flash_worker, args=(text, seconds, leave_on, _flash_stop),
        daemon=True)
    _flash_thread.start()


def flash_time_up():
    flash_message(TIME_UP_TEXT, FLASH_SECONDS)


def flash_warning():
    flash_message(WARNING_TEXT, WARNING_FLASH_SECONDS)


# ----------------------------------------------------------------------------
# Build today's event list
# ----------------------------------------------------------------------------
def at(day, hhmm):
    h, m = map(int, hhmm.split(":"))
    return datetime(day.year, day.month, day.day, h, m)


def build_events(day):
    events = []  # (datetime, description, function)
    for service, segments in SERVICES.items():
        for start, end, label in segments:
            s, e = at(day, start), at(day, end)
            secs = int((e - s).total_seconds())
            mins = secs // 60
            events.append((s, f"[{service}] START {label} ({mins} min)",
                           lambda secs=secs: start_timer(secs)))
            if mins >= MIN_LENGTH_FOR_WARNING:
                events.append((e - timedelta(minutes=WARN_MINUTES),
                               f"[{service}] WARNING {label}",
                               flash_warning))
            long_seg = mins >= MIN_LENGTH_FOR_WARNING
            events.append((e, f"[{service}] END {label}",
                           (lambda: (stop_timer(), flash_time_up()))
                           if (long_seg or FLASH_ALL_SEGMENTS)
                           else stop_timer))
    # End the old timer before starting the next, even with unordered CSV rows.
    events.sort(key=lambda x: (x[0], 0 if "] END " in x[1] else 1))
    return events


# ----------------------------------------------------------------------------
def main():
    global HOST, PORT
    p = argparse.ArgumentParser()
    p.add_argument("--host", default=HOST)
    p.add_argument("--port", type=int, default=PORT)
    p.add_argument("--check", action="store_true", help="test connection and exit")
    p.add_argument("--dry-run", action="store_true", help="print schedule and exit")
    p.add_argument("--any-day", action="store_true", help="allow running on non-Sundays")
    p.add_argument("--schedule", default=None, help="path to schedule CSV")
    p.add_argument("--test-message", action="store_true",
                   help="show the warning, then flash TIME IS UP, then exit")
    p.add_argument("--use-built-in", action="store_true",
                   help="explicitly use the built-in example schedule")
    args = p.parse_args()
    HOST, PORT = args.host, args.port

    if args.check:
        info = api("GET", "/version")
        print("Connected:", info.get("host_description"))
        for t in api("GET", "/timers"):
            print("Timer:", t["id"]["name"], t.get("countdown"))
        return

    if args.test_message:
        print(f"Flashing warning for {WARNING_FLASH_SECONDS} seconds...")
        flash_warning()
        time.sleep(WARNING_FLASH_SECONDS + 3)
        stop_flashing()
        time.sleep(1.5)
        print(f"Flashing TIME IS UP for {FLASH_SECONDS} seconds...")
        flash_time_up()
        time.sleep(FLASH_SECONDS + 2)
        print("Done.")
        return

    global SERVICES
    sched_path = args.schedule or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), SCHEDULE_FILE)
    if args.use_built_in:
        if args.schedule:
            p.error("--use-built-in cannot be combined with --schedule")
        print("Using built-in example schedule.")
    elif os.path.isfile(sched_path):
        SERVICES = load_schedule(sched_path)
        print(f"Loaded schedule from {sched_path}")
    else:
        sys.exit(f"Schedule not found: {sched_path}. Supply a CSV or explicitly use --use-built-in.")

    today = datetime.now().date()
    events = build_events(today)

    if args.dry_run:
        for when, desc, _ in events:
            print(when.strftime("%H:%M"), desc)
        return

    if today.weekday() != 6 and not args.any_day:
        sys.exit("Today is not Sunday. Use --any-day to run anyway.")

    # Fail before touching the stage if the configured timer is unavailable.
    try:
        find_timer()
    except Exception as exc:
        sys.exit(f"Preflight failed: {exc}")
    print(f"Scheduler running for {today}. Leave this window open. Ctrl+C to stop.")
    fired = set()
    now = datetime.now()

    try:
        # If started mid-segment, catch up: run the current segment's start now.
        for i, (when, desc, fn) in enumerate(events):
            if when <= now:
                fired.add(i)
        for i, (when, desc, fn) in enumerate(events):
            if "START" in desc and when <= now:
                nxt_end = next((w for w, d, _ in events[i + 1:] if "END" in d), None)
                if nxt_end and now < nxt_end:
                    remaining = int((nxt_end - now).total_seconds())
                    print(f"Joined mid-segment: {desc} - {remaining // 60}m left")
                    try:
                        start_timer(remaining)
                    except Exception as exc:
                        print("  ! failed:", exc)

        while True:
            now = datetime.now()
            for i, (when, desc, fn) in enumerate(events):
                if i not in fired and when <= now:
                    fired.add(i)
                    print(now.strftime("%H:%M:%S"), desc)
                    try:
                        fn()
                    except Exception as exc:  # keep running even if one call fails
                        print("  ! failed:", exc)
            if len(fired) == len(events):
                wait_for_flashing()
                print("All services finished. Done.")
                return
            time.sleep(1)
    finally:
        stop_flashing()
        for cleanup in (stop_timer, hide_stage_message):
            try:
                cleanup()
            except Exception as exc:
                print("  ! shutdown cleanup failed:", exc)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
