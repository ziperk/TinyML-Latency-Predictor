import unittest

from pilot import compare, expansion, drift


class Pilot(unittest.TestCase):
    def test_pair(self):
        base = dict(values={"control": [100]*400}, first=[100]*200)
        for delta in (10, 11):
            other = dict(values={"control": [100]*400}, first=[100]*189+[100+delta]*11)
            shifts = compare(base, other)
            self.assertEqual(shifts, [0, 0, 0, delta])
            self.assertEqual(max(shifts)*4 <= 40, delta == 10)
            self.assertEqual(compare(other, base), shifts)

    def test_expansion(self):
        self.assertEqual(expansion([10]*400+[20]*400+[30]*800), [[0, 10], [10, 10]])
        with self.assertRaises(ValueError):
            expansion([10]*1599)

    def test_drift(self):
        self.assertEqual(drift([[2, 10], [1, 13], [3, 11]]), [2, 3])

