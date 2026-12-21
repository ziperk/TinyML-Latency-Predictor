import json
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from pipeline.errors import PipelineError
from pipeline.ingest.registry import ROOT, load_registry
from pipeline.ingest.tml3 import parse
from pipeline.validate.selection import select


class StreamTests(unittest.TestCase):
    def setUp(self):
        self.attempt = load_registry(ROOT / "pipeline/registries/pilot-003.json")[0]
        self.raw = self.attempt.read_log()
        self.lines = self.raw.splitlines(keepends=True)
        self.indices = [i for i, line in enumerate(self.lines) if line.startswith(b"TML3 ")]

    def change(self, index, **updates):
        line = self.indices[index]
        row = json.loads(self.lines[line][5:])
        row.update(updates)
        self.lines[line] = b"TML3 " + json.dumps(row).encode() + b"\r\n"

    def test_content_independent_of_hash(self):
        for index, key, value in [
            (0, "scale_us", 1000), (0, "step_us", 1000), (0, "read95_us", 501),
            (3, "seq", 2), (3, "start", 0), (3, "pre_start", 1720701),
            (3, "during_cpu", -1), (3, "pre_cpu", 80000), (3, "output", [0]*4),
            (3, "busy_us", 1000), (3, "post_end", 2041696),
        ]:
            with self.subTest(key=key):
                self.lines = self.raw.splitlines(keepends=True)
                self.change(index, **{key: value})
                with self.assertRaises(PipelineError):
                    parse(self.attempt, b"".join(self.lines))

    def test_missing_and_reordered(self):
        i = self.indices[3]
        for pair in [[self.lines[i]], self.lines[i:i+2][::-1]]:
            with self.assertRaises(PipelineError):
                parse(self.attempt, b"".join(self.lines[:i] + pair + self.lines[i+2:]))

    def test_wrong_device_settings(self):
        for changes in ({"tick_hz": 1000}, {"pm": True}, {"cpu_mhz": 240}):
            attempt = replace(self.attempt, manifest={**self.attempt.manifest, **changes})
            with self.assertRaisesRegex(PipelineError, "configuration"):
                parse(attempt, self.raw)

    def test_log_hash_is_independent_of_content_validation(self):
        with TemporaryDirectory() as tmp:
            log = Path(tmp) / "copy.log"
            log.write_bytes(b"boot\n" + self.raw)
            changed = replace(self.attempt, log_path=log)
            self.assertEqual(len(parse(changed, log.read_bytes()).samples), 50)
            with self.assertRaisesRegex(PipelineError, "log_hash"):
                changed.read_log()

    def test_slow_last_invoke_is_kept(self):
        last = json.loads(self.lines[self.indices[-2]][5:])
        self.change(-2, end=last["end"]+900000, post_end=last["post_end"]+900000)
        stream = parse(self.attempt, b"".join(self.lines))
        selected, _ = select(self.attempt, stream, "test")
        self.assertEqual(len(selected), 40)
        self.assertEqual(selected[-1].y_us, last["end"]-last["start"]+900000)
