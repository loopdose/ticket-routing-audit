"""Exercise the action entry point in a separate, temporary caller workspace."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent
SAMPLE = ROOT / "examples/ticket-classification/sample.json"


class RoutingTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.workspace = Path(tmp.name)
        self.batch = json.loads(SAMPLE.read_text(encoding="utf-8"))

    def invoke(self, name="audits/new batch.json", *, raw=None, invalid=False):
        root = self.workspace
        if name == "audits/new batch.json":
            (root / "audits").mkdir(exist_ok=True)
            data = json.dumps(self.batch) if raw is None else raw
            (root / name).write_text(data, encoding="utf-8")
        summary = root / "summary"
        output = root / "outputs"
        for path in (summary, output):
            path.write_text("", encoding="utf-8")
        env = dict(PATH=os.environ["PATH"], GITHUB_WORKSPACE=str(root),
                   ROUTING_BATCH=name, GITHUB_STEP_SUMMARY=str(summary), GITHUB_OUTPUT=str(output))
        run = subprocess.run([sys.executable, "-I", "-S", "-B", str(ROOT / "audit.py")],
                             cwd=root, env=env, text=True, capture_output=True)
        log = summary.read_text(encoding="utf-8")
        values = dict(line.split("=", 1) for line in output.read_text(encoding="utf-8").splitlines())
        self.assertNotIn("private-label", log + str(values) + run.stderr + run.stdout)
        if invalid:
            self.assertNotEqual(run.returncode, 0)
            self.assertEqual((log, values), ("", {}))
            self.assertNotIn("Traceback", run.stderr)
            return
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("Batch SHA-256", log)
        self.assertEqual(set(values), {"decision", "winner", "results"})
        self.assertNotIn("T3", log)
        self.assertIn("Repeat the audit", log)
        return values["decision"], values["winner"], json.loads(values["results"])

    def test_example_without_checkout(self):
        status, winner, rows = self.invoke("public-example")
        self.assertEqual((status, winner), ("winner", "1"))
        self.assertEqual([r["cost_per_accepted_micros"] for r in rows], [8000, 10000])

    def test_two_reviews_in_one_job(self):
        self.batch["contract"]["acceptance"]["min_acceptance_rate"] = 0.9
        self.batch["tickets"][0]["id"] = "private-label"
        status, winner, rows = self.invoke()
        self.assertEqual((status, winner), ("winner", "2"))
        self.assertFalse(rows[0]["meets_minimum"])
        self.assertEqual(rows[0]["retries"], 1)
        self.batch["tickets"][2]["router-a"] = "access"
        status, winner, rows = self.invoke()
        self.assertEqual((status, winner, rows[0]["cost_per_accepted_micros"]), ("winner", "1", 6000))

    def test_no_qualifier(self):
        for row in self.batch["tickets"]:
            row["router-a"] = row["router-b"] = None
        self.assertEqual(self.invoke()[:2], ("no-qualifier", ""))

    def test_incomplete_cost(self):
        self.batch["runs"]["router-a"]["batch_costs_usd_micros"]["provider"] = None
        self.assertEqual(self.invoke()[:2], ("incomplete-cost", ""))

    def test_exact_costs_break_truncated_tie(self):
        costs = self.batch["runs"]["router-a"]["batch_costs_usd_micros"]
        costs["provider"] = 26000
        self.assertEqual(self.invoke()[:2], ("tie", ""))
        costs["provider"] += 1
        status, winner, rows = self.invoke()
        self.assertEqual(rows[0]["cost_per_accepted_micros"], rows[1]["cost_per_accepted_micros"])
        self.assertEqual((status, winner), ("winner", "2"))

    def test_bad_ids_and_thresholds(self):
        row = self.batch["tickets"][1]
        for ident in ["T1", " T1 ", " ", 3, None]:
            row["id"] = ident
            self.invoke(invalid=True)
        row["id"] = "T2"
        for floor in [0, -1, 1.01, None, True]:
            self.batch["contract"]["acceptance"]["min_acceptance_rate"] = floor
            self.invoke(invalid=True)

    def test_invalid_inputs(self):
        for name in ["", "missing.json", str(SAMPLE), "../private-label.json"]:
            self.invoke(name, invalid=True)
        for text in ['{"private-label":', '{"a":1,"a":2}', 'null']:
            self.invoke(raw=text, invalid=True)
        self.batch["tickets"][0]["reference"] = " "
        self.invoke(invalid=True)


if __name__ == "__main__":
    unittest.main()
