import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from collect import acquire
from protocol import validate, OUTPUT, LEVELS
from report import describe, render


class Port:
    def __init__(self, chunks, failure=None):
        self.chunks = iter(chunks)
        self.failure = failure

    def write(self, data):
        assert data == b"G"

    def read(self, n):
        item = next(self.chunks, None)
        if item is not None:
            return item
        if self.failure:
            raise OSError("disconnected")
        return b""


def fixture():
    rows = []
    for p, (profile, busy) in enumerate(LEVELS.items()):
        rows.append(dict(kind="cost", profile=profile, busy_us=busy, step_us=1,
                         scale_us=1000000, empty95_us=1, read95_us=5))
        for i in range(10):
            seq = 10*p+i+1
            a = seq*500000
            rows.append(dict(kind="sample", seq=seq, profile=profile, busy_us=busy,
                             warmup=i < 2, reads=1+i%2, pre_start=a, pre_end=a+50000,
                             pre_cpu=5*busy, start=a+1, end=a+300001,
                             post_end=a+300002, during_cpu=25*busy, output=OUTPUT))
            rows[-1]["start"] += 50000
    return rows+[dict(kind="end", count=50)]


READY = b"READY3 esp32-01-1 "+b"a"*64+b"\n"


def stream(rows):
    return [READY]+[b"TML3 "+json.dumps(row).encode()+b"\n" for row in rows]


class Pilot(unittest.TestCase):
    def test_damage(self):
        for key, value in (("seq", 9), ("pre_cpu", 1), ("start", 1), ("reads", True),
                           ("end", 0), ("profile", "other"), ("output", [0]*4)):
            rows = fixture()
            rows[1][key] = value
            with self.assertRaises(ValueError, msg=key):
                validate(rows)
        for rows in (fixture()[:-1], fixture()[1:], fixture()*2):
            with self.assertRaises(ValueError):
                validate(rows)

    def test_break_retry_and_timeout(self):
        with tempfile.TemporaryDirectory() as tmp:
            chunks = [READY, b"TML3 {"]
            for failure in (True, False):
                folder = acquire(lambda: Port(chunks, failure), Path(tmp), {"build_id":"a"*64},
                                 idle=0.01)
                meta = json.loads((folder/"manifest.json").read_bytes())
                self.assertEqual(meta["status"], "failed")
                self.assertEqual((folder/"serial.log").read_bytes(), b"".join(chunks))
                self.assertIn("disconnected" if failure else "timeout", meta["reason"])
            good = acquire(lambda: Port(stream(fixture())), Path(tmp), {"build_id":"a"*64})
            self.assertEqual(len(list(Path(tmp).iterdir())), 3)
            meta = json.loads((good/"manifest.json").read_bytes())
            self.assertEqual(meta["status"], "complete")
            self.assertEqual(meta["sha256"], hashlib.sha256((good/"serial.log").read_bytes()).hexdigest())

    def test_summary(self):
        samples = validate(fixture())
        summary = describe(samples, 250000)
        self.assertEqual(summary["control"]["over"], 0)
        self.assertEqual(summary["high"]["n"], 8)
        self.assertEqual(summary["high"]["median_us"], 250000)
        self.assertIsNone(describe(samples, None)["high"]["over"])
        self.assertIn("high", render(samples))
