import unittest

from check_log import validate, budget, grow, stable
from test_serial import C, P, R, OUT, fixture, encode


class Measurement(unittest.TestCase):
    def test_damage(self):
        for i, edits in [(3, dict(scale_check=False)), (3, dict(min_positive_us=None)),
                         (6, dict(end_us=1)), (8, dict(start_us=1)),
                         (9, dict(residual_us=-1)), (9, dict(worker_after_us=1)),
                         (9, dict(valid=False)), (9, dict(residual_us=2))]:
            rows = fixture()
            rows[i].update(edits)
            with self.assertRaises(ValueError):
                validate(encode(rows), C, P, R, OUT)
        rows = fixture()
        rows[6].update(elapsed_us=0, end_us=rows[6]["start_us"])
        with self.assertRaises(ValueError):
            validate(encode(rows), C, P, R, OUT)

    def test_timer(self):
        self.assertTrue(budget(400, 10, 10, 40))
        for args in [(399, 10, 0, 40), (399, 1, 10, 40), (800, 11, 0, 40),
                     (800, 1, 11, 40), (0, 1, 1, 40), (400, 0, 0, 40)]:
            self.assertFalse(budget(*args))

    def test_warmup(self):
        self.assertFalse(stable([10]*299, 4))
        self.assertTrue(stable([10]*200+[12]*100, 4))
        self.assertFalse(stable([10]*200+[13]*100, 4))

    def test_growth(self):
        ok = dict(block=1, largest=200, free=70000, minimum=66000, stack=2048,
                  extra=100, longest=1000, errors=False)
        self.assertTrue(grow(**ok))
        for k, v in dict(block=4, largest=99, free=65635, minimum=65535,
                         stack=2047, longest=500000, errors=True).items():
            with self.subTest(k=k):
                self.assertFalse(grow(**dict(ok, **{k: v})))
