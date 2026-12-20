"""Synthetic contract examples only."""
import json
import unittest
from copy import deepcopy

from config_id import canonical, digest
from check_log import validate, reservation

C = dict(board_id="test", model_id="m", input_id="i", reference_id="r",
         block_size=1, pause_ticks=1, baud=115200, core=1, priority=2,
         cpu_hz=160000000, tick_hz=100, pm=False, timer="esp_timer_get_time",
         reads=4, expected=dict(empty=1, warmup=1, control=1))
P = dict(exp="test", mode="pilot", protocol_id="p")
R = dict(run="test-1", build_id="e", config_id=digest(canonical(C)),
         exp=P["exp"], protocol_id=P["protocol_id"])
OUT = [-128, -109, -77, 58]


def fixture():
    rows = []

    def add(kind, **fields):
        rows.append(dict(v=1, kind=kind, exp="test", run="test-1", line=len(rows)+1, **fields))

    add("begin", mode=P["mode"], **{k: v for k, v in R.items() if k not in ("run", "exp")},
        **{k: C[k] for k in "board_id model_id input_id reference_id expected block_size pause_ticks baud".split()},
        reset_reason=1)
    state = dict(chip="ESP32", cpu_hz=160000000, tick_hz=100, pm=False, core=1,
                 priority=2, free_bytes=150000, min_free_bytes=140000, largest_bytes=90000,
                 arena_bytes=40960, arena_used_bytes=6812, stack_free_bytes=5000,
                 tasks=[dict(name=n, state=s, core=1, priority=p)
                        for n, s, p in [("worker", "blocked", 2), ("manager", "running", 1)]])
    add("state", point="before", **state)
    add("reference", input_id="i", output=OUT, max_abs_error=0, **{"pass": True})
    add("clock", source=C["timer"], nominal_us=1, reads=4, delta_hist=[[0, 2], [1, 1]],
        min_positive_us=1, zero_count=2, scale_check=True, **{"pass": True})
    t = 1000000
    for i, (phase, y) in enumerate(zip(C["expected"], (0, 100, 100000)), 1):
        add("sample", phase=phase, seq=i, block=i, start_us=t+1, end_us=t+1+y,
            elapsed_us=y, input_id="i" if y else None, status="ok", output=OUT if y else None,
            max_abs_error=0 if y else None, **{"pass": True})
        add("window", phase=phase, block=i, first_seq=i, last_seq=i, start_us=t, end_us=t+y+4,
            core=1, idle_before_us=1, idle_after_us=1, worker_before_us=t-500000,
            worker_after_us=t-500000+y+1, residual_us=3, valid=True)
        t += y+50000
    add("state", point="after", **state)
    add("end", actual=C["expected"], failed=0, blocks=3, lines=12, status="complete")
    return deepcopy(rows)


def encode(rows):
    return "".join("TML1 "+json.dumps(row)+"\n" for row in rows)


class Serial(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(validate(encode(fixture()), C, P, R, OUT)["M"], 100000)

    def test_lines(self):
        lines = encode(fixture()).splitlines(True)
        for replacement in ([], lines[4:6], lines[5:6], lines[:1], ["boot\n"],
                            ["X"+lines[4]], [lines[4].replace("{", '{"v":1,', 1)]):
            with self.assertRaises(ValueError):
                validate("".join(lines[:4]+replacement+lines[5:]), C, P, R, OUT)
        for bad in (lines[:-1], lines[1:], lines+lines[:1], lines[::-1]):
            with self.assertRaises(ValueError):
                validate("".join(bad), C, P, R, OUT)

    def test_fields(self):
        for index, key, value in [
            (0, "v", 2), (0, "v", True), (0, "config_id", "x"), (0, "build_id", "x"),
            (0, "expected", dict(C["expected"], control=True)), (1, "tasks", []),
            (1, "tasks", [dict(name="bad", core=2, priority=25, state="")]),
            (2, "output", OUT[:-1]+[59]), (3, "delta_hist", [[1, 1], [0, 2]]),
            (3, "zero_count", 1), (3, "reads", 3), (3, "nominal_us", 1000),
            (4, "input_id", "i"), (5, "extra", None), (6, "phase", "control"),
            (8, "seq", 2), (8, "line", 8), (8, "output", None), (8, "pass", 1),
            (8, "elapsed_us", 100), (9, "first_seq", 2), (10, "cpu_hz", 240000000),
            (11, "failed", 1), (11, "actual", dict(C["expected"], control=0))]:
            rows = fixture()
            rows[index][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate(encode(rows), C, P, R, OUT)

    def test_registry(self):
        self.assertEqual(reservation(False, False), "cancelled")
        self.assertEqual(reservation(True, False), "incomplete")
        for record in (dict(R, run="test-2"), dict(R, protocol_id="x")):
            with self.assertRaises(ValueError):
                validate(encode(fixture()), C, P, record, OUT)
        self.assertEqual(canonical(C), canonical(dict(reversed(list(C.items())))))
        for x in (1.0, None, "я"):
            with self.assertRaises(ValueError):
                canonical({"x": x})

    def test_histogram_and_tasks(self):
        for pair in ([[0, 0], [1, 3]], [[0, 2], [1, True]], [[1, 2], [1, 1]], [[0, 3]]):
            rows = fixture()
            rows[3]["delta_hist"] = pair
            with self.assertRaises(ValueError):
                validate(encode(rows), C, P, R, OUT)
        for key, value in (("name", ""), ("state", False), ("priority", 25), ("core", 2),
                           ("priority", True), ("other", 0)):
            rows = fixture()
            rows[1]["tasks"][0][key] = value
            with self.assertRaises(ValueError):
                validate(encode(rows), C, P, R, OUT)

    def test_canonical_bytes(self):
        self.assertEqual(canonical({"z": [True, {"b": 1, "a": 0}]}),
                         b'{"z":[true,{"a":0,"b":1}]}')
        self.assertEqual(digest(canonical(C)), digest(canonical(dict(reversed(list(C.items()))))))
