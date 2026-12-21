"""Synthetic control records and decision boundaries."""
import unittest
from check_log import validate
from test_serial import fixture, encode, C, P, R, OUT
from summary import stats, decide, ratio, check_order, audit, missing


class Control(unittest.TestCase):
    def test_records_to_decision(self):
        rows = fixture()
        rows[0]["mode"] = "control"
        result = validate(encode(rows), C, dict(P, mode="control"), R, OUT)
        series = stats(result["values"]["control"])
        self.assertTrue(decide([series]*3)["pass"])
        self.assertEqual(series["max"], 100000)

    def test_ranks(self):
        self.assertEqual(stats(list(range(20, 0, -1))),
                         dict(n=20, q1=5, median=10, q3=15, p95=19, iqr=10, max=20))
        self.assertEqual(stats([1]*20+[800])["p95"], 1)
        self.assertIsNone(ratio(0, 0))
        self.assertFalse(decide([])["pass"])
        self.assertFalse(decide([stats([1])]*2)["pass"])

    def test_limits(self):
        for key in ("median", "p95"):
            for shift in (12640, 12641):
                base = stats([100000]*10+[130000]*10)
                last = dict(base)
                last[key] += shift
                report = decide([base, base, last])
                self.assertEqual(report["pass"], shift == 12640)
                self.assertEqual(report[key], shift)
            self.assertTrue(decide([base, base, last], 12641, 12641)["pass"])

    def test_attempts(self):
        runs = [f"esp32-01-{i}" for i in (4, 5, 6)]
        check_order(runs, runs)
        for actual in [runs[:2], runs[::-1], runs+[runs[0]], runs[:2]+["esp32-01-7"]]:
            with self.assertRaises(ValueError):
                check_order(runs, actual)
        with self.assertRaises(ValueError):
            check_order(runs+[runs[0]], runs+[runs[0]])
        with self.assertRaises(ValueError):
            check_order(runs, [runs[0]]*3)

    def test_identity(self):
        expected = dict(mode="control", exp="c20-v1", config_id="a", build_id="b", protocol_id="p")
        audit(expected, expected)
        for key in expected:
            with self.assertRaises(ValueError):
                audit(dict(expected, **{key: "pilot"}), expected)

    def test_loss(self):
        lines = encode(fixture()).encode().splitlines(keepends=True)
        self.assertEqual(missing(b"".join(lines[:4]+lines[5:]+lines[-1:]), 12), 1)
        self.assertEqual(missing(b"", 12), 12)

    def test_manifest(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from config_id import digest
        from summary import verify_manifest
        with TemporaryDirectory() as tmp:
            root = Path(tmp)/"exp"
            root.mkdir()
            path = root/"serial.log"
            path.write_bytes(b"evidence")
            manifest = root.parent/"manifest.md"
            manifest.write_text(digest(path.read_bytes())+"  serial.log", encoding="utf-8")
            verify_manifest(root, manifest)
            path.write_bytes(b"replacement")
            with self.assertRaises(ValueError):
                verify_manifest(root, manifest)

    def test_exact_bound_and_one_over(self):
        for key in ("median", "p95"):
            base = stats([100000]*10+[130000]*10)
            for difference in (12640, 12641):
                last = dict(base)
                last[key] += difference
                result = decide([base, base, last], 12640, 12640)
                self.assertEqual(result["pass"], difference == 12640)
