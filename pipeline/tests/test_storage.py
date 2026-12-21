import json
import tempfile
import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path

from pipeline.__main__ import main
from pipeline.dataset.storage import publish, write_csv, write_json
from pipeline.errors import PipelineError
from pipeline.ingest.registry import ROOT


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stderr(StringIO()))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "v1"

    def test_exact_bytes(self):
        with publish(self.out) as staging:
            write_json(staging / "data.json", {"z": None, "a": "µ"})
            write_csv(staging / "calls.csv", ("seq", "y_us"), [{"y_us": None, "seq": 3}])
            self.assertFalse(self.out.exists())
        self.assertEqual((self.out / "data.json").read_bytes(),
                         '{"a":"µ","z":null}\n'.encode())
        self.assertEqual((self.out / "calls.csv").read_bytes(), b"seq,y_us\n3,\n")

    def test_failure_removes_staging(self):
        with self.assertRaises(PipelineError) as error:
            with publish(self.out) as staging:
                write_json(staging / "bad.json", {"x": float("nan")})
        self.assertEqual(error.exception.code, 2)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_destination_created_during_publication(self):
        with self.assertRaises(PipelineError) as error:
            with publish(self.out) as staging:
                write_json(staging / "data.json", {})
                self.out.mkdir()
        self.assertEqual(error.exception.code, 5)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_incomplete_csv_row_is_not_published(self):
        with self.assertRaisesRegex(PipelineError, "invalid_csv_row"):
            with publish(self.out) as staging:
                write_csv(staging / "calls.csv", ("seq", "y_us"), [{"seq": 3}])
        self.assertFalse(self.out.exists())

    def test_archive_report_and_conflict(self):
        registry = ROOT / "pipeline/registries/pilot-003.json"
        args = ["check-registry", "--registry", str(registry), "--out", str(self.out)]
        self.assertEqual(main(args), 0)
        report = self.out / "attempts.json"
        data = report.read_bytes()
        rows = json.loads(data)
        self.assertEqual([r["purpose"] for r in rows], ["pilot", "fault", "retry"])
        self.assertEqual([r["decision"] for r in rows], ["review", "rejected", "review"])
        self.assertEqual(rows[1]["elapsed_us"], 2110882)
        self.assertEqual(rows[2]["retry_of"], rows[1]["series"])
        self.assertEqual(main(args), 5)
        self.assertEqual(report.read_bytes(), data)

    def test_separate_failure_report(self):
        path = self.root / "bad.json"
        args = ["check-registry", "--registry", str(path), "--out", str(self.out)]
        for expected in [3, 2, 4]:
            if expected == 2:
                path.write_bytes(b"{}")
            if expected == 4:
                data = json.loads((ROOT / "pipeline/registries/pilot-003.json").read_bytes())
                data["attempts"] = []
                path.write_text(json.dumps(data), encoding="utf-8")
            self.assertEqual(main(args), expected)
            self.assertFalse(self.out.exists())
        reports = list(self.root.glob("v1.failure-*.json"))
        self.assertEqual(sorted(json.loads(p.read_bytes())["code"] for p in reports), [2, 3, 4])
