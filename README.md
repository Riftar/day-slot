# Day Slot

Find a one-day timetable for tasks that share people, rooms, or equipment. Day Slot searches for a feasible arrangement around resource availability, task windows, and prerequisites.

## Quick start

Requires Python 3.9 or newer.

```sh
python3 fixtures/generate.py
python3 -m unittest discover -s tests -v
python3 day_slot.py fixtures/studio.json
python3 day_slot.py fixtures/studio.json --json
```

Use a JSON file or `-` for standard input.

```json
{
  "step_minutes": 15,
  "resources": {
    "Studio": [["09:00", "12:00"], ["13:00", "16:00"]]
  },
  "tasks": [
    {"id": "prepare", "duration": 45, "resources": ["Studio"]},
    {"id": "record", "duration": 50, "resources": ["Studio"],
     "after": ["prepare"], "window": ["10:00", "16:00"]}
  ]
}
```

Task IDs are unique. Durations are in whole minutes. Start times follow the chosen grid from midnight (15 minutes by default), and end times may fall between grid points. A window uses 24-hour `HH:MM` with `24:00` as the end of the day. An omitted task window spans the full day. Tasks on different resources may overlap. A task without resources only has its own window and dependency constraints.

The MVP supports up to 100 tasks on one day. It returns the first feasible schedule in deterministic search order. Exit codes are 0 for a schedule, 1 for invalid input, 2 for a proven conflict, and 3 when the search hits `--max-states` before it can decide.

Everything runs locally with Python's standard library. MIT licensed.
