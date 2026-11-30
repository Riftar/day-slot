"""Generate an example day and a deliberately infeasible day."""

import json
from pathlib import Path


def main():
    day = {
        "step_minutes": 15,
        "resources": {
            "Mira": [["09:00", "12:00"], ["13:00", "15:00"]],
            "Ari": [["09:30", "12:00"]],
            "Studio": [["10:00", "12:00"], ["13:00", "15:00"]],
        },
        "tasks": [
            {"id": "outline", "duration": 45, "resources": ["Mira"]},
            {"id": "record", "duration": 60, "resources": ["Mira", "Studio"], "after": ["outline"]},
            {"id": "prepare-assets", "duration": 30, "resources": ["Ari"]},
            {"id": "review", "duration": 30, "resources": ["Ari", "Mira"],
             "after": ["record", "prepare-assets"]},
        ],
    }
    impossible = {
        "resources": {"Bench": [["09:00", "10:00"]]},
        "tasks": [
            {"id": "assembly", "duration": 45, "resources": ["Bench"]},
            {"id": "testing", "duration": 45, "resources": ["Bench"]},
        ],
    }
    for name, data in (("studio.json", day), ("conflict.json", impossible)):
        Path(__file__).with_name(name).write_text(
            json.dumps(data, indent=2) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    main()
