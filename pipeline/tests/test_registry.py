import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from pipeline.ingest.registry import ROOT, RULES_SHA256, load_registry
from pipeline.errors import PipelineError


def digest(data):
    return hashlib.sha256(data).hexdigest()


class RegistryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "registry.json"
        self.rows = []
        self.add_attempt(1, "2026-01-02T00:01:00+05:00")
        self.add_attempt(2, "2026-01-01T20:01:00+00:00")

    def add_attempt(self, number, start):
        series = f"{number:032x}"
        directory = self.root / "data/raw/example" / series
        directory.mkdir(parents=True)
        run = f"esp32-01-{number}"
        build = "a" * 64
        log = f"READY3 {run} {build}\r\n".encode()
        (directory / "serial.log").write_bytes(log)
        common = dict(exp="example", series=series, board="esp32-01",
                      device_run=run, build_id=build)
        manifest = dict(**common, started=start, finished=start, command=["test"],
                        status="complete", reason=None, version="TML3-v1",
                        sha256=digest(log), cpu_mhz=160, tick_hz=100, core=1,
                        pm=False, priorities=[2, 3], seed=None, idf="5.5.6",
                        python="3.11.2", busy_us={"control": 0})
        path = directory / "manifest.json"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        self.rows.append(dict(**common, format="TML3-v1", purpose="pilot",
                              group_id=series, config_id=None, source="synthetic",
                              config_reason="legacy_missing_config_id",
                              manifest=path.relative_to(self.root).as_posix(),
                              manifest_sha256=digest(path.read_bytes())))

    def load(self):
        data = dict(version=1, rules_sha256=RULES_SHA256, attempts=self.rows)
        self.path.write_text(json.dumps(data), encoding="utf-8")
        return load_registry(self.path, root=self.root)

    def test_timezone_order_and_elapsed(self):
        first, second = self.load()
        self.assertLess(first.started, second.started)
        self.assertEqual((second.started - first.started).total_seconds(), 3600)

    def test_missing_and_changed_log(self):
        log = (self.root / self.rows[0]["manifest"]).with_name("serial.log")
        log.write_bytes(b"changed")
        with self.assertRaisesRegex(PipelineError, "log_hash"):
            self.load()
        log.unlink()
        with self.assertRaisesRegex(PipelineError, "missing_log"):
            self.load()

    def test_changed_manifest(self):
        with (self.root / self.rows[0]["manifest"]).open("ab") as stream:
            stream.write(b" ")
        with self.assertRaisesRegex(PipelineError, "manifest_hash"):
            self.load()

    def test_invalid_identity_and_purpose(self):
        for key, value, reason in [
            ("device_run", "esp32-01-2", "duplicate_run"),
            ("build_id", "b" * 64, "build_id"),
            ("purpose", "other", "purpose"),
            ("purpose", "main", "synthetic"),
            ("purpose", "retry", "retry"),
            ("manifest", "../manifest.json", "path"),
            ("config_reason", "", "config"),
        ]:
            with self.subTest(key=key, value=value):
                original = self.rows[0][key]
                self.rows[0][key] = value
                with self.assertRaisesRegex(PipelineError, reason):
                    self.load()
                self.rows[0][key] = original

    def test_duplicate_attempt(self):
        self.rows.append(self.rows[0])
        with self.assertRaisesRegex(PipelineError, "duplicate_attempt"):
            self.load()

    def test_duplicate_json_key(self):
        self.path.write_bytes(b'{"version":1,"version":1}')
        with self.assertRaisesRegex(PipelineError, "duplicate_key"):
            load_registry(self.path, root=self.root)

    def test_archive_role_and_retry_link(self):
        source = ROOT / "pipeline/registries/pilot-003.json"
        for index, field, value, reason in [
            (0, "purpose", "main", "archive_purpose"),
            (2, "retry_of", "0" * 32, "retry_origin"),
            (2, "group_id", "unrelated", "retry_origin"),
        ]:
            with self.subTest(field=field):
                data = json.loads(source.read_bytes())
                data["attempts"][index][field] = value
                self.path.write_text(json.dumps(data), encoding="utf-8")
                with self.assertRaisesRegex(PipelineError, reason):
                    load_registry(self.path)

    def test_untrusted_or_reversed_time_even_with_updated_hash(self):
        row = self.rows[0]
        path = self.root / row["manifest"]
        manifest = json.loads(path.read_bytes())
        for finish, reason in [
            ("2026-01-02T00:02:00", "invalid_time"),
            ("2026-01-01T18:59:00Z", "negative_duration"),
        ]:
            with self.subTest(finish=finish):
                manifest["finished"] = finish
                path.write_text(json.dumps(manifest), encoding="utf-8")
                row["manifest_sha256"] = digest(path.read_bytes())
                with self.assertRaisesRegex(PipelineError, reason):
                    self.load()
