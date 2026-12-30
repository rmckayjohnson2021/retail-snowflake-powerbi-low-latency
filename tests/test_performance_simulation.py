import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import simulate_performance_incident as simulation


def task(key, ms, parents=()):
    return dict(id=key, ms=ms, depends_on=list(parents), label=key, layer="model")


class IncidentSimulationTests(unittest.TestCase):
    def test_parallel_branches_overlap_and_join_waits_for_longest(self):
        tasks = [task("join", 50, ["a", "b"]), task("b", 300, ["start"]),
                 task("a", 200, ["start"]), task("start", 100)]
        result = simulation.timeline(tasks)
        self.assertEqual(result["wall_ms"], 450)
        self.assertEqual(result["total_work_ms"], 650)
        self.assertEqual(result["critical_path"], ["start", "b", "join"])

    def test_invalid_graphs_fail_instead_of_reporting_partial_results(self):
        for tasks in ([task("a", 1), task("a", 2)], [task("a", 1, ["missing"])],
                      [task("a", 1, ["b"]), task("b", 1, ["a"])]):
            with self.subTest(tasks=tasks), self.assertRaises(ValueError):
                simulation.timeline(tasks)

    def test_invalid_durations_and_unbounded_recipes_are_rejected(self):
        for value in (-1, float("nan"), float("inf"), True, "30"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                simulation.timeline([task("a", value)])
        for waves, lanes in ((0, 1), (1, 101), (1.5, 1), (100, 100)):
            with self.subTest(waves=waves, lanes=lanes), self.assertRaises(ValueError):
                simulation.expand(dict(waves=waves, lanes=lanes, stages=[dict(label="x", layer="model", ms=1)]))

    def test_three_equal_symptoms_require_different_interventions(self):
        report = simulation.replay(json.loads(simulation.FIXTURE.read_text()))
        cases = {case["id"]: {v["id"]: v["replay"] for v in case["variants"]} for case in report["cases"]}
        for variants in cases.values():
            self.assertEqual(variants["baseline"]["wall_ms"], 1_800_000)
        self.assertEqual(cases["directquery"]["baseline"]["total_work_ms"], 5_400_000)
        self.assertEqual(cases["directquery"]["source_only"]["wall_ms"], 900_000)
        self.assertEqual(cases["import_model"]["source_only"]["wall_ms"], cases["import_model"]["baseline"]["wall_ms"])

    def test_simulations_cannot_omit_their_evidence_classification(self):
        with self.assertRaises(ValueError):
            simulation.replay(dict(kind="measured", cases=[], assumptions=[]))
        report = simulation.replay(json.loads(simulation.FIXTURE.read_text()))
        self.assertIn("SIMULATED", report["kind"])
        for case in report["cases"]:
            for variant in case["variants"]:
                result = variant["replay"]
                self.assertEqual(sum(result["critical_path_layers_ms"].values()), result["wall_ms"])


if __name__ == "__main__":
    unittest.main()
