"""Verify the frozen attempt registry before interpreting sample records."""

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath

from collector.protocol import READY
from pipeline.errors import PipelineError

ROOT = Path(__file__).resolve().parents[2]
PURPOSES = ("pilot", "fault", "retry", "qualification", "sizing", "h1_pilot",
            "radio_pilot", "main")
ARCHIVE = {
    "esp32-01-51": ("load-003-pilot", "pilot"),
    "esp32-01-52": ("load-003-disconnect", "fault"),
    "esp32-01-53": ("load-003-disconnect", "retry"),
}
RULES = dict(version=1, purposes=PURPOSES, archive=ARCHIVE,
             legacy_null="legacy_missing_config_id", formats=["TML3-v1", "TML4", "TML4R"])
RULES_SHA256 = hashlib.sha256(
    json.dumps(RULES, sort_keys=True, separators=(",", ":")).encode()
).hexdigest()


@dataclass(frozen=True)
class Attempt:
    entry: dict
    manifest: dict
    started: datetime
    finished: datetime
    log_path: Path
    decision: str
    reason: str | None

    def read_log(self) -> bytes:
        # Recheck on consumption so a changed file cannot slip past the first scan.
        data = _read(self.log_path, "log", self.entry["series"])
        if hashlib.sha256(data).hexdigest() != self.manifest["sha256"]:
            raise PipelineError(3, "log_hash", self.entry["series"])
        return data


def _read(path, name, context):
    try:
        return path.read_bytes()
    except OSError as exc:
        raise PipelineError(3, f"missing_{name}", context) from exc


def _object(data, code, context):
    def unique(items):
        result = dict(items)
        if len(result) != len(items):
            raise PipelineError(code, "duplicate_key", context)
        return result

    def invalid(value):
        raise ValueError(value)

    try:
        result = json.loads(data.decode("utf-8"), object_pairs_hook=unique,
                            parse_constant=invalid)
        if not isinstance(result, dict):
            raise ValueError
        return result
    except ValueError as exc:
        raise PipelineError(code, "invalid_json", context) from exc


def _time(value, series):
    try:
        stamp = datetime.fromisoformat(value)
        if stamp.tzinfo is None:
            raise ValueError
        return stamp.astimezone(timezone.utc)
    except (ValueError, TypeError, OverflowError) as exc:
        raise PipelineError(3, "invalid_time", series) from exc


def _entry(row):
    required = ("exp", "series", "purpose", "source", "group_id", "board", "device_run",
                "build_id", "format", "manifest", "manifest_sha256")
    if not isinstance(row, dict):
        raise PipelineError(2, "invalid_attempt")
    for field in required:
        if not isinstance(row.get(field), str) or not row[field].strip():
            raise PipelineError(2, "invalid_field", field)
    series = row["series"]
    if not re.fullmatch("[0-9a-f]{32}", series):
        raise PipelineError(2, "invalid_series")
    for field in ("build_id", "manifest_sha256"):
        if not re.fullmatch("[0-9a-f]{64}", row[field]):
            raise PipelineError(2, field, series)
    if row["format"] not in RULES["formats"] or row["source"] not in ("hardware", "synthetic"):
        raise PipelineError(2, "invalid_source", series)
    if "config_id" not in row:
        raise PipelineError(2, "missing_config_id", series)
    if row["config_id"] is None:
        if row["format"] != "TML3-v1" or row.get("config_reason") != RULES["legacy_null"]:
            raise PipelineError(2, "invalid_config", series)
    elif not isinstance(row["config_id"], str) or not row["config_id"].strip():
        raise PipelineError(2, "invalid_config", series)

    purpose = row["purpose"]
    if purpose not in PURPOSES:
        raise PipelineError(2, "invalid_purpose", series)
    if row["source"] == "synthetic" and purpose == "main":
        raise PipelineError(3, "synthetic_main", series)
    if row["exp"] in {exp for exp, _ in ARCHIVE.values()}:
        if (ARCHIVE.get(row["device_run"]) != (row["exp"], purpose)
                or row["format"] != "TML3-v1" or row["source"] != "hardware"):
            raise PipelineError(3, "archive_purpose", series)
    if purpose == "retry" and not isinstance(row.get("retry_of"), str):
        raise PipelineError(2, "retry_link", series)
    if purpose != "retry" and row.get("retry_of") is not None:
        raise PipelineError(2, "retry_link", series)


def verify_entry(row, root=ROOT):
    series = row["series"]
    relative = Path(row["manifest"])
    try:
        path = (root / relative).resolve()
        log = (path.parent / "serial.log").resolve()
    except (ValueError, OSError, RuntimeError) as exc:
        raise PipelineError(2, "invalid_path", series) from exc
    if (PureWindowsPath(row["manifest"]).anchor or ".." in relative.parts
            or not path.is_relative_to(root) or not log.is_relative_to(root)
            or path.name != "manifest.json" or log.parent != path.parent):
        raise PipelineError(2, "invalid_path", series)
    raw = _read(path, "manifest", series)
    if hashlib.sha256(raw).hexdigest() != row["manifest_sha256"]:
        raise PipelineError(3, "manifest_hash", series)
    m = _object(raw, 3, series)
    for field in ("series", "exp", "board", "device_run", "build_id"):
        if m.get(field) != row[field]:
            raise PipelineError(3, field, series)
    if m.get("version") != row["format"] or m.get("purpose", row["purpose"]) != row["purpose"]:
        raise PipelineError(3, "format_or_purpose", series)
    if m.get("config_id", row["config_id"]) != row["config_id"]:
        raise PipelineError(3, "config_id", series)
    if row["format"] == "TML3-v1" and "config_id" not in m and row["config_id"] is not None:
        raise PipelineError(3, "config_id", series)
    if (not isinstance(m.get("command"), list) or not m["command"]
            or not all(isinstance(s, str) for s in m["command"])
            or "seed" not in m or m.get("status") not in ("complete", "failed")
            or not isinstance(m.get("sha256"), str)
            or not re.fullmatch("[0-9a-f]{64}", m["sha256"])):
        raise PipelineError(3, "manifest_schema", series)
    for field in ("cpu_mhz", "tick_hz", "core", "pm", "priorities", "idf", "python"):
        if m.get(field) is None:
            raise PipelineError(3, "missing_condition", field)
    started, finished = (_time(m.get(k), series) for k in ("started", "finished"))
    if finished < started:
        raise PipelineError(3, "negative_duration", series)

    failed = m["status"] == "failed"
    if failed and not m.get("reason"):
        raise PipelineError(3, "missing_reason", series)
    # A complete source still requires sample-level validation before eligibility.
    attempt = Attempt(row, m, started, finished, log,
                      "rejected" if failed else "review",
                      m["reason"] if failed else "pending_sample_validation")
    data = attempt.read_log()
    if row["format"] == "TML3-v1":
        ready = [match.groups() for line in data.splitlines(keepends=True)
                 if (match := READY.fullmatch(line))]
        expected = (row["device_run"].encode(), row["build_id"].encode())
        if ready != [expected] and (ready or not failed):
            raise PipelineError(3, "ready_identity", series)
    elif not failed:
        prefix = row["format"].encode() + b" "
        records = (line[len(prefix):] for line in data.splitlines() if line.startswith(prefix))
        begin = _object(next(records, b""), 3, series)
        if begin.get("kind") != "begin" or any(
            begin.get(k) != row[k] for k in ("series", "exp", "device_run", "config_id", "build_id")
        ):
            raise PipelineError(3, "begin_identity", series)
    return attempt


def read_entries(path: Path) -> list[dict]:
    registry = _object(_read(path, "registry", path.name), 2, path.name)
    rows = registry.get("attempts")
    if type(registry.get("version")) is not int or registry["version"] != 1 or not isinstance(rows, list):
        raise PipelineError(2, "registry_schema")
    if registry.get("rules_sha256") != RULES_SHA256:
        raise PipelineError(2, "rules_hash")
    if not rows:
        raise PipelineError(4, "empty_registry")
    keys, runs = set(), set()
    for row in rows:
        _entry(row)
        key = row["exp"], row["series"]
        run = row["board"], row["device_run"]
        if key in keys:
            raise PipelineError(2, "duplicate_attempt", row["series"])
        if run in runs:
            raise PipelineError(3, "duplicate_run", row["device_run"])
        keys.add(key)
        runs.add(run)

    return rows


def validate_links(attempts):
    by_key = {(a.entry["exp"], a.entry["series"]): a for a in attempts}
    for attempt in attempts:
        row = attempt.entry
        if row["purpose"] == "retry":
            previous = by_key.get((row["exp"], row["retry_of"]))
            if (previous is None or previous is attempt or previous.finished > attempt.started
                    or previous.entry["group_id"] != row["group_id"]
                    or previous.entry["board"] != row["board"]
                    or previous.manifest["status"] != "failed"):
                raise PipelineError(3, "retry_origin", row["series"])
    return sorted(attempts, key=lambda a: (a.started, a.entry["exp"], a.entry["series"]))


def load_registry(path: Path, *, root: Path = ROOT) -> list[Attempt]:
    return validate_links([verify_entry(row, root.resolve()) for row in read_entries(path)])
