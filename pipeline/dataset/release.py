"""Freeze and independently replay a TML3 archive release."""

import hashlib
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from pipeline.dataset.audit import ARCHIVE_PATH, inspect_archive
from pipeline.dataset.build import tables
from pipeline.dataset.storage import publish, write_json
from pipeline.errors import PipelineError
from pipeline.ingest.registry import ROOT, RULES_SHA256

SOURCES = (
    "collector/protocol.py", "pipeline/ingest/registry.py", "pipeline/ingest/tml3.py",
    "pipeline/validate/timing.py", "pipeline/validate/selection.py",
    "pipeline/dataset/audit.py", "pipeline/dataset/build.py",
    "pipeline/dataset/storage.py", "pipeline/dataset/release.py",
)


def version_name(value):
    if (not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}", value)
            or value.endswith(".") or Path(value).is_reserved()):
        raise PipelineError(2, "invalid_version")
    return value


def digest(path, *, normalize_lf=False):
    data = path.read_bytes()
    if normalize_lf:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def _render(registry, directory, version, parent, parent_hash):
    result = inspect_archive(registry, version)
    counts = tables(result, directory)
    index = dict(
        dataset_id=version, parent_id=parent, parent_index_sha256=parent_hash,
        schema_version=1, status="frozen", time_unit="us", scope="TML3-v1 pilot only",
        events_observed=False, rules_sha256=RULES_SHA256,
        registry=ARCHIVE_PATH.relative_to(ROOT).as_posix(),
        registry_lf_sha256=digest(ARCHIVE_PATH, normalize_lf=True),
        source_code_lf_sha256={name: digest(ROOT / name, normalize_lf=True) for name in SOURCES},
        inputs=[{k: row[k] for k in ("exp", "series", "manifest", "manifest_sha256", "log_sha256")}
                for row in result.attempts],
        parameters=dict(warmups_per_phase=2, phases=5, working_per_phase=8,
                        purpose="pilot", duration_filter=None),
        transformations=["validate_registry", "validate_tml3", "select_pilot",
                         "exclude_warmups", "derive_windows", "lag_within_series"],
        features=dict(pre_cpu="sample.pre_cpu", pre_duration_us="pre_end - pre_start",
                      previous_y_us="previous working end - start in this series, null at first"),
        target="y_us = end - start",
        checks=dict(archive="passed", incomplete_fault_expected=True,
                    decisions={r["device_run"]: r["decision"] for r in result.attempts}),
        rows=counts, files={name: digest(directory / name) for name in counts},
    )
    write_json(directory / "dataset.json", index)


def _verify_one(directory):
    index = directory / "dataset.json"
    try:
        version = version_name(directory.name)
        data = json.loads(index.read_bytes())
        if not isinstance(data, dict) or data.get("dataset_id") != version:
            raise PipelineError(3, "dataset_identity")
        parent = data["parent_id"]
        parent_hash = None
        if parent is not None:
            parent_path = directory.parent / version_name(parent)
            if parent_path.is_symlink() or parent_path == directory:
                raise PipelineError(3, "invalid_parent")
            parent_hash = digest(parent_path / "dataset.json")
        with TemporaryDirectory() as tmp:
            replay = Path(tmp)
            _render(ARCHIVE_PATH, replay, version, parent, parent_hash)
            if {p.name for p in replay.iterdir()} != {p.name for p in directory.iterdir()}:
                raise PipelineError(3, "dataset_files")
            for expected in replay.iterdir():
                actual = directory / expected.name
                if actual.is_symlink() or expected.read_bytes() != actual.read_bytes():
                    raise PipelineError(3, "replay_mismatch", expected.name)
        return parent
    except (OSError, KeyError, ValueError) as exc:
        raise PipelineError(3, "invalid_dataset", directory.name) from exc


def verify(dataset):
    seen = set()
    while True:
        if dataset in seen:
            raise PipelineError(3, "parent_cycle")
        seen.add(dataset)
        parent = _verify_one(dataset)
        if parent is None:
            return
        dataset = dataset.parent / parent


def build(registry, target, parent=None):
    version = version_name(target.name)
    parent_hash = None
    if parent is not None:
        previous = target.parent / version_name(parent)
        if previous == target or previous.is_symlink():
            raise PipelineError(2, "invalid_parent")
        verify(previous)
        parent_hash = digest(previous / "dataset.json")
    with publish(target) as staging:
        _render(registry, staging, version, parent, parent_hash)
