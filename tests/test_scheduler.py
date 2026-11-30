from itertools import combinations
import json
from pathlib import Path
import subprocess
import sys
import unittest

from scheduler import clock, parse, possible_starts, solve


ROOT = Path(__file__).resolve().parents[1]


def fixture(name):
    return json.loads((ROOT / "fixtures" / name).read_text())


class ScheduleTests(unittest.TestCase):
    def test_fixture_respects_all_constraints(self):
        problem = parse(fixture("studio.json"))
        result = solve(problem)
        self.assertEqual(result, solve(problem))
        self.assertEqual(result.status, "scheduled")
        self.assertEqual(result.starts.keys(), problem.tasks.keys())
        for name, start in result.starts.items():
            task = problem.tasks[name]
            self.assertEqual(start % 15, 0)
            self.assertLessEqual(task.window[0], start)
            self.assertLessEqual(start + task.duration, task.window[1])
            for resource in task.resources:
                self.assertTrue(any(
                    first <= start and start + task.duration <= last
                    for first, last in problem.resources[resource]
                ))
            for prerequisite in task.after:
                finished = result.starts[prerequisite] + problem.tasks[prerequisite].duration
                self.assertLessEqual(finished, start)
        for first, second in combinations(problem.tasks.values(), 2):
            if set(first.resources) & set(second.resources):
                a, b = result.starts[first.name], result.starts[second.name]
                self.assertTrue(a + first.duration <= b or b + second.duration <= a)

    def test_search_recovers_from_earliest_start_that_blocks_other_task(self):
        problem = parse({
            "resources": {"Bench": [["08:45", "09:30"]]},
            "tasks": [
                {"id": "a-short", "duration": 15, "resources": ["Bench"],
                 "window": ["09:00", "09:30"]},
                {"id": "b-long", "duration": 30, "resources": ["Bench"]},
            ],
        })
        result = solve(problem)
        self.assertEqual({name: clock(start) for name, start in result.starts.items()},
                         {"a-short": "09:15", "b-long": "08:45"})

    def test_adjacent_availability_is_continuous_and_midnight_end_is_valid(self):
        problem = parse({
            "resources": {"Bench": [["23:45", "24:00"], ["23:30", "23:45"]]},
            "tasks": [{"id": "test", "duration": 30, "resources": ["Bench"]}],
        })
        self.assertEqual(possible_starts(problem, problem.tasks["test"]), (1410,))

    def test_limited_search_is_distinct_from_infeasibility(self):
        conflict = solve(parse(fixture("conflict.json")))
        self.assertEqual(conflict.status, "unsatisfiable")
        self.assertEqual(conflict.starts, {})
        limited = solve(parse(fixture("studio.json")), max_states=1)
        self.assertEqual(limited.status, "limit")
        self.assertEqual(limited.states, 1)
        self.assertEqual(limited.starts, {})

    def test_empty_domain_names_the_task(self):
        problem = parse({
            "resources": {"Bench": []},
            "tasks": [{"id": "test", "duration": 30, "resources": ["Bench"]}],
        })
        result = solve(problem)
        self.assertEqual(result.status, "unsatisfiable")
        self.assertEqual(result.states, 0)
        self.assertIn("test", result.reason)

    def test_bad_inputs_are_rejected(self):
        for payload, message in (
            ({"tasks": [{"id": "a", "duration": 5, "after": ["a"]}]}, "cycle"),
            ({"tasks": [{"id": "a", "duration": 5, "resources": ["Bench"]}]}, "unknown resources"),
            ({"tasks": [{"id": "a", "duration": 5, "after": ["b"]}]}, "unknown tasks"),
            ({"tasks": [{"id": "a", "duration": True}]}, "duration"),
            ({"tasks": [{"id": "a", "duration": 5, "window": ["09:00", "24:01"]}]}, "time"),
        ):
            with self.subTest(payload=payload), self.assertRaisesRegex(ValueError, message):
                parse(payload)

    def test_cli_json_and_exit_codes(self):
        command = [sys.executable, "day_slot.py", "--json"]
        cases = (
            (["fixtures/studio.json"], 0, "scheduled"),
            (["fixtures/conflict.json"], 2, "unsatisfiable"),
            (["fixtures/studio.json", "--max-states", "1"], 3, "limit"),
        )
        for args, code, status in cases:
            with self.subTest(status=status):
                run = subprocess.run(command + args, cwd=ROOT, text=True, capture_output=True)
                self.assertEqual(run.returncode, code)
                self.assertEqual(json.loads(run.stdout)["status"], status)
        run = subprocess.run(command + ["-"], cwd=ROOT, text=True, input="{", capture_output=True)
        self.assertEqual(run.returncode, 1)
        self.assertIn("day-slot:", run.stderr)
