import json
import tempfile
import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from pipeline.__main__ import main
from pipeline.ingest.registry import ROOT


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stderr(StringIO()))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.registry = ROOT / "pipeline/registries/pilot-003.json"
        self.args = ["build", "--registry", str(self.registry), "--out", str(self.root)]
        self.out = self.root / "v1"
        self.assertEqual(main(self.args + ["--version", "v1"]), 0)

    def verify(self, name="v1"):
        return main(["verify", "--dataset", str(self.root / name)])

    def test_repeat_and_parent(self):
        original = {p.name:p.read_bytes() for p in self.out.iterdir()}
        self.assertEqual(self.verify(), 0)
        self.assertEqual(main(self.args + ["--version", "v1"]), 5)
        self.assertEqual(main(self.args + ["--version", "v2", "--parent", "v1"]), 0)
        self.assertEqual(self.verify("v2"), 0)
        index = json.loads((self.root / "v2/dataset.json").read_bytes())
        self.assertEqual(index["parent_id"], "v1")
        self.assertEqual(original, {p.name:p.read_bytes() for p in self.out.iterdir()})

    def test_index_and_table_tampering(self):
        index = self.out / "dataset.json"
        saved = index.read_bytes()
        for field, value in [("parameters", {}), ("parent_id", "other"), ("events_observed", True)]:
            data = json.loads(saved)
            data[field] = value
            index.write_text(json.dumps(data), encoding="utf-8")
            self.assertEqual(self.verify(), 3)
        index.write_bytes(saved)
        (self.out / "targets.csv").write_bytes(b"changed")
        self.assertEqual(self.verify(), 3)

    def test_changed_log_and_interruption(self):
        read = Path.read_bytes
        def changed(path):
            return read(path) + (b"x" if path.name == "serial.log" else b"")
        with patch.object(Path, "read_bytes", changed):
            self.assertEqual(self.verify(), 3)
        with patch("pipeline.dataset.build.write_csv", side_effect=OSError):
            self.assertEqual(main(self.args + ["--version", "broken"]), 5)
        self.assertFalse((self.root / "broken").exists())
