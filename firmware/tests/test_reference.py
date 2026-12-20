import unittest

import reference as ref


class ReferenceTests(unittest.TestCase):
    def test_artifacts(self):
        ref.check_saved()

    def test_input(self):
        data = ref.input_bytes()
        self.assertEqual(len(data), 1960)
        self.assertEqual(data[:4], bytes([128, 165, 202, 239]))
        for bad in (data[:-1], data[::-1]):
            with self.assertRaises(ValueError):
                ref.verify_bytes(bad, ref.digest(data))

    def test_model_hash(self):
        with self.assertRaises(ValueError):
            ref.verify_bytes(ref.MODEL.read_bytes(), "0" * 64)

    def test_metadata(self):
        info = ref.describe(ref.interpreter().get_input_details()[0])
        ref.validate_input(info)
        for key, value in (("shape", [1960]), ("dtype", "uint8"),
                           ("scale", 0), ("zero_point", 128)):
            with self.subTest(field=key), self.assertRaises(ValueError):
                ref.validate_input({**info, key: value})

    def test_compare_all_codes(self):
        y = [-128, 90, -100, -118]
        self.assertTrue(ref.matches(y, y))
        self.assertTrue(ref.matches(y, y[:3] + [-117], 1))
        for bad in (y[:-1], y[:3] + [-117], y[:3] + [float("nan")],
                    y[:3] + [float("inf")], y[:3] + [-118.0], [y]):
            self.assertFalse(ref.matches(y, bad))
