import subprocess
import sys
import unittest
from pathlib import Path


class OfflineCliTests(unittest.TestCase):
    def run_cli(self, *args):
        # Exclude site-packages so even an installed pyserial is unavailable.
        return subprocess.run(
            [sys.executable, "-S", "-m", "pipeline", *args],
            cwd=Path(__file__).resolve().parents[2],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

    def test_help_without_serial(self):
        result = self.run_cli("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("python -m pipeline", result.stdout)

    def test_invalid_command(self):
        self.assertEqual(self.run_cli("unknown").returncode, 2)
