from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree

from plots import render
from summary import stats


class PlotTest(unittest.TestCase):
    def test_positions_and_counts(self):
        series = [[252818, 252263]*800 for _ in range(3)]
        rows = [dict(run=f"esp32-01-{i}", **stats(v)) for i, v in enumerate(series)]
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            render(folder, rows, series)
            svgs = {p.stem: ElementTree.parse(p) for p in folder.glob("*.svg")}
            self.assertEqual(len(svgs), 5)
            self.assertEqual(len(svgs["sequence"].findall(".//{*}circle")), 4800)
            labels = [t.text for t in svgs["position"].findall(".//{*}text")]
            self.assertEqual(labels.count("Δ +555 мкс"), 3)
            bars = svgs["histogram"].findall(".//{*}rect/{*}title")
            self.assertEqual(sum(int(t.text.split()[-1]) for t in bars), 4800)
