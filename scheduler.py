"""Parse and solve single-day scheduling problems."""

from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
import re
from typing import Optional


Interval = tuple[int, int]
DAY = (0, 1440)


@dataclass(frozen=True)
class Task:
    name: str
    duration: int
    resources: tuple[str, ...]
    after: tuple[str, ...]
    window: Interval


@dataclass(frozen=True)
class Problem:
    step: int
    resources: dict[str, tuple[Interval, ...]]
    tasks: dict[str, Task]


@dataclass(frozen=True)
class Result:
    status: str
    starts: dict[str, int]
    states: int
    reason: Optional[str] = None


def minute(value) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]|24:00", value):
        raise ValueError(f"expected an HH:MM time, got {value!r}")
    hours, minutes = map(int, value.split(":"))
    return hours * 60 + minutes


def clock(value: int) -> str:
    hours, minutes = divmod(value, 60)
    return f"{hours:02d}:{minutes:02d}"


def interval(value) -> Interval:
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError("expected a two-element time window")
    start, end = map(minute, value)
    if start >= end:
        raise ValueError("window start must precede its end")
    return start, end


def merged(windows: list[Interval]) -> tuple[Interval, ...]:
    output: list[Interval] = []
    for start, end in sorted(windows):
        if output and start <= output[-1][1]:
            previous_start, previous_end = output[-1]
            output[-1] = (previous_start, max(previous_end, end))
        else:
            output.append((start, end))
    return tuple(output)


def names(value, field: str) -> tuple[str, ...]:
    if not isinstance(value, list) or any(
        not isinstance(name, str) or not name.strip() for name in value
    ):
        raise ValueError(f"{field} must be a list of nonempty names")
    if len(set(value)) != len(value):
        raise ValueError(f"{field} contains duplicate names")
    return tuple(value)


def parse(data) -> Problem:
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    step = data.get("step_minutes", 15)
    if type(step) is not int or not 1 <= step <= 60:
        raise ValueError("step_minutes must be an integer from 1 to 60")

    raw_resources = data.get("resources", {})
    if not isinstance(raw_resources, dict):
        raise ValueError("resources must map names to availability windows")
    resources = {}
    for name, windows in raw_resources.items():
        if not isinstance(name, str) or not name.strip() or not isinstance(windows, list):
            raise ValueError("resources must map nonempty names to lists of windows")
        resources[name] = merged([interval(window) for window in windows])

    raw_tasks = data.get("tasks")
    if not isinstance(raw_tasks, list) or not 1 <= len(raw_tasks) <= 100:
        raise ValueError("tasks must be a list of 1 to 100 tasks")
    tasks = {}
    for entry in raw_tasks:
        if not isinstance(entry, dict):
            raise ValueError("each task must be an object")
        name = entry.get("id")
        if not isinstance(name, str) or not name.strip() or name in tasks:
            raise ValueError("each task must have a unique, nonempty id")
        duration = entry.get("duration")
        if type(duration) is not int or not 1 <= duration <= 1440:
            raise ValueError(f"{name!r} needs a duration from 1 to 1440 minutes")
        needed = names(entry.get("resources", []), f"{name} resources")
        unknown = sorted(set(needed) - resources.keys())
        if unknown:
            raise ValueError(f"{name!r} uses unknown resources: {', '.join(unknown)}")
        after = names(entry.get("after", []), f"{name} after")
        window = interval(entry["window"]) if "window" in entry else DAY
        tasks[name] = Task(name, duration, needed, after, window)

    for task in tasks.values():
        unknown = sorted(set(task.after) - tasks.keys())
        if unknown:
            raise ValueError(f"{task.name!r} depends on unknown tasks: {', '.join(unknown)}")
    try:
        tuple(TopologicalSorter({task.name: task.after for task in tasks.values()}).static_order())
    except CycleError as exc:
        raise ValueError("dependency cycle: " + " -> ".join(exc.args[1])) from None
    return Problem(step, resources, tasks)


def possible_starts(problem: Problem, task: Task) -> tuple[int, ...]:
    start, end = task.window
    first = ((start + problem.step - 1) // problem.step) * problem.step
    return tuple(
        candidate
        for candidate in range(first, end - task.duration + 1, problem.step)
        if all(
            any(begin <= candidate and candidate + task.duration <= finish
                for begin, finish in problem.resources[resource])
            for resource in task.resources
        )
    )


class SearchLimit(Exception):
    pass


def solve(problem: Problem, max_states: int = 50_000) -> Result:
    if max_states < 1:
        raise ValueError("max_states must be positive")
    tasks = problem.tasks
    domains = {name: possible_starts(problem, task) for name, task in tasks.items()}
    missing = sorted(name for name, starts in domains.items() if not starts)
    if missing:
        return Result("unsatisfiable", {}, 0, "No allowed start for: " + ", ".join(missing))

    # Each relation is relative to the task being assigned.
    relations: dict[str, dict[str, str]] = {name: {} for name in tasks}
    for name, task in tasks.items():
        for other_name, other in tasks.items():
            if name in other.after:
                relations[name][other_name] = "before"
            elif other_name in task.after:
                relations[name][other_name] = "after"
            elif name != other_name and not set(task.resources).isdisjoint(other.resources):
                relations[name][other_name] = "separate"

    assigned: dict[str, int] = {}
    visited = 0

    def search(remaining: dict[str, tuple[int, ...]]) -> Optional[dict[str, int]]:
        nonlocal visited
        if visited == max_states:
            raise SearchLimit
        visited += 1
        if not remaining:
            return assigned.copy()

        name = min(remaining, key=lambda item: (len(remaining[item]), item))
        others = {item: starts for item, starts in remaining.items() if item != name}
        for start in remaining[name]:
            end = start + tasks[name].duration
            restricted = others.copy()
            for other, relation in relations[name].items():
                if other not in others:
                    continue
                length = tasks[other].duration
                if relation == "before":
                    valid = tuple(point for point in others[other] if point >= end)
                elif relation == "after":
                    valid = tuple(point for point in others[other] if point + length <= start)
                else:
                    valid = tuple(
                        point for point in others[other] if point >= end or point + length <= start
                    )
                if not valid:
                    break
                restricted[other] = valid
            else:
                assigned[name] = start
                found = search(restricted)
                del assigned[name]
                if found is not None:
                    return found
        return None

    try:
        starts = search(domains)
    except SearchLimit:
        return Result("limit", {}, visited, "Search limit reached before finding a schedule.")
    if starts is None:
        return Result("unsatisfiable", {}, visited, "No schedule satisfies all constraints.")
    return Result("scheduled", starts, visited)


def timetable(problem: Problem, result: Result) -> list[dict]:
    return [
        {
            "id": name,
            "start": clock(start),
            "end": clock(start + problem.tasks[name].duration),
            "resources": list(problem.tasks[name].resources),
        }
        for name, start in sorted(result.starts.items(), key=lambda item: (item[1], item[0]))
    ]
