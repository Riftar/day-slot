"""Schedule a day's tasks around resource availability and task dependencies."""

import argparse
import json
from pathlib import Path
import sys

from scheduler import parse, solve, timetable


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="path to a scheduling problem in JSON, or - for stdin")
    parser.add_argument("--json", action="store_true", help="return a JSON result")
    parser.add_argument("--max-states", type=int, default=50_000, help="maximum search states")
    args = parser.parse_args()

    try:
        source = sys.stdin.read() if args.input == "-" else Path(args.input).read_text(encoding="utf-8")
        problem = parse(json.loads(source))
        result = solve(problem, args.max_states)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"day-slot: {exc}\n")

    rows = timetable(problem, result)
    if args.json:
        print(json.dumps({
            "status": result.status,
            "states": result.states,
            "reason": result.reason,
            "schedule": rows,
        }, indent=2))
    elif result.reason:
        print(result.reason)
    else:
        for row in rows:
            resources = f" ({', '.join(row['resources'])})" if row["resources"] else ""
            print(f"{row['start']}  {row['end']}  {row['id']}{resources}")
    return {"scheduled": 0, "unsatisfiable": 2, "limit": 3}[result.status]


if __name__ == "__main__":
    sys.exit(main())
