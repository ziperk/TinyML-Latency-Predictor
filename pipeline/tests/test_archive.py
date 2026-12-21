import csv
import json
import tempfile
import unittest
from pathlib import Path

from pipeline.__main__ import main
from pipeline.errors import PipelineError
from pipeline.ingest.registry import ROOT, load_registry

REGISTRY = ROOT / "pipeline/registries/pilot-003.json"


def rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_source_rows(self):
        self.assertEqual(main(["build", "--registry", str(REGISTRY), "--out",
                               str(self.root), "--version", "pilot"]), 0)
        out = self.root / "pilot"
        calls = rows(out / "calls.csv")
        targets = rows(out / "targets.csv")
        features = rows(out / "features.csv")
        self.assertEqual([len(calls), len(targets), len(features)], [40]*3)
        source = load_registry(REGISTRY)[0]
        raw = source.read_log().splitlines()
        expected = [(i, json.loads(line[5:])) for i, line in enumerate(raw, 1)
                    if line.startswith(b"TML3 ") and b'"warmup":false' in line]
        self.assertEqual(len(expected), 40)
        previous = ""
        for (number, sample), call, target, feature in zip(expected, calls, targets, features):
            for row in (call, target, feature):
                self.assertEqual(row["series"], source.entry["series"])
                self.assertEqual(int(row["seq"]), sample["seq"])
            self.assertEqual(int(call["line"]), number)
            self.assertEqual(int(target["y_us"]), sample["end"]-sample["start"])
            self.assertEqual(feature["previous_y_us"], previous)
            self.assertNotIn("during_cpu", feature)
            previous = target["y_us"]
        self.assertEqual(targets[0]["y_us"], "252667")
        self.assertEqual(rows(out / "changes.csv"), [])
        self.assertFalse(json.loads((out / "dataset.json").read_bytes())["events_observed"])
        exclusions = rows(out / "exclusions.csv")
        self.assertEqual(sum(r["code"] == "warmup" for r in exclusions), 10)
        self.assertEqual({r["code"] for r in exclusions}, {"warmup", "incomplete", "purpose"})

    def test_audit(self):
        out = self.root / "audit"
        self.assertEqual(main(["audit", "--registry", str(REGISTRY), "--out", str(out)]), 0)
        pilot, fault, retry = rows(out / "attempts.csv")
        self.assertEqual((pilot["selected"], fault["selected"], retry["selected"]), ("40","0","0"))
        self.assertEqual((fault["records"], fault["warmups"], fault["partial_line"]), ("2","1","57"))
        self.assertEqual(retry["retry_of"], fault["series"])
        report = json.loads((out / "audit.json").read_bytes())
        self.assertEqual(report["roles"]["fault"]["lost_records"], 54)
        self.assertEqual(report["roles"]["pilot"]["after"]["levels_us"],
                         {"0":8, "1000":16, "2000":8, "4000":8})
        self.assertIsNone(report["roles"]["pilot"]["after"]["inside"])

    def test_config_contract(self):
        data = json.loads(REGISTRY.read_bytes())
        row = data["attempts"][0]
        self.assertIsNone(row["config_id"])
        self.assertEqual(row["config_reason"], "legacy_missing_config_id")
        path = self.root / "r.json"
        for fmt, value in [("TML4", None), ("TML4R", None), ("TML3-v1", "other"),
                           ("TML3-v1", None)]:
            row.update(format=fmt, config_id=value)
            if fmt == "TML3-v1" and value is None:
                del row["config_id"]
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(PipelineError, "config"):
                load_registry(path)
