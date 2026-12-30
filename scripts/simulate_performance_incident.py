"""Replay fictional 30-minute incidents locally; never connect to Snowflake or Power BI."""
from __future__ import annotations

import argparse
import base64
from collections import Counter
import html
import json
import math
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "docs/scenarios/performance-incidents.json"
LABEL = "SIMULATED — chosen teaching inputs; not measured Power BI or production performance"


def timeline(tasks):
    """Earliest-start dependency replay, unlimited concurrency except explicit edges.

    This is a dependency graph, not an emulation of the Power BI scheduler.
    Total work can exceed elapsed time. No clock waiting or work is performed.
    """
    index = {}
    for task in tasks:
        if task["id"] in index:
            raise ValueError("Duplicate task ID")
        ms = task["ms"]
        if isinstance(ms, bool) or not isinstance(ms, (int, float)) or not math.isfinite(ms) or ms < 0:
            raise ValueError("Task durations must be finite, nonnegative milliseconds")
        index[task["id"]] = task
    pending = dict(index)
    finished = {}
    while pending:
        ready = [task for task in pending.values() if all(p in finished for p in task["depends_on"])]
        if not ready:
            raise ValueError("Cyclic dependencies or missing task IDs")
        for task in ready:
            parents = task["depends_on"]
            parent = max(parents, key=lambda p: finished[p]["end_ms"]) if parents else None
            start = finished[parent]["end_ms"] if parent else 0
            finished[task["id"]] = dict(task, start_ms=start, end_ms=start + task["ms"], critical_parent=parent)
            del pending[task["id"]]
    last = max(finished, key=lambda k: finished[k]["end_ms"]) if finished else None
    wall = finished[last]["end_ms"] if last else 0
    path = []
    while last is not None:
        path.append(last)
        last = finished[last]["critical_parent"]
    path.reverse()
    layers = Counter()
    for key in path:
        layers[finished[key]["layer"]] += finished[key]["ms"]
    return dict(wall_ms=wall, total_work_ms=sum(t["ms"] for t in tasks),
                critical_path=path, critical_path_layers_ms=dict(layers), tasks=list(finished.values()))


def expand(recipe):
    """Expand the fixture's explicit barrier-separated waves and parallel lanes."""
    for key in ("waves", "lanes"):
        if type(recipe[key]) is not int or not 1 <= recipe[key] <= 100:
            raise ValueError("Wave and lane counts must be integers between 1 and 100")
    stages = recipe["stages"]
    if not stages or recipe["waves"] * recipe["lanes"] * len(stages) > 5000:
        raise ValueError("Scenario must contain between one and 5,000 tasks")
    tasks, previous_wave = [], []
    for wave in range(recipe["waves"]):
        final_tasks = []
        for lane in range(recipe["lanes"]):
            parents = previous_wave
            for stage_index, stage in enumerate(stages):
                key = f"w{wave + 1}-l{lane + 1}-s{stage_index + 1}"
                tasks.append(dict(id=key, label=stage["label"], layer=stage["layer"], ms=stage["ms"],
                                  wave=wave + 1, lane=lane + 1, depends_on=list(parents)))
                parents = [key]
            final_tasks.extend(parents)
        previous_wave = final_tasks
    return tasks


def replay(fixture):
    if "SIMULATED" not in fixture["kind"]:
        raise ValueError("The input must explicitly identify itself as simulated")
    cases = []
    for case in fixture["cases"]:
        variants = [dict(v, replay=timeline(expand(v))) for v in case["variants"]]
        cases.append(dict(case, variants=variants))
    return dict(kind=LABEL, assumptions=fixture["assumptions"], cases=cases,
                actual_measurements="See docs/evidence/10m-sql-benchmark.json in the repository for separate measured SQL results. No simulated duration is a forecast or a measured improvement.")


def render(report):
    template = (ROOT / "docs/templates/performance-walkthrough.html").read_text(encoding="utf-8")
    logo = 'data:image/png;base64,' + base64.b64encode((ROOT / 'powerbi/assets/agiletech-logo.png').read_bytes()).decode('ascii')
    payload = json.dumps(report, ensure_ascii=True).replace("<", "\\u003c")
    return template.replace("__SIMULATION_DATA__", payload).replace("__BRAND_LOGO__", html.escape(logo, quote=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / ".local/performance-incident")
    args = parser.parse_args()
    report = replay(json.loads(FIXTURE.read_text(encoding="utf-8")))
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "simulation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (args.out / "index.html").write_text(render(report), encoding="utf-8")
    print(LABEL)
    for case in report["cases"]:
        print(case["title"])
        for variant in case["variants"]:
            result = variant["replay"]
            print(f"  {variant['label']}: {result['wall_ms'] / 1000:g}s modeled elapsed; {result['total_work_ms'] / 1000:g}s summed work")
    print(f"Saved interactive walkthrough to {args.out / 'index.html'}; no cloud queries or artificial waits.")


if __name__ == "__main__":
    main()
