"""Stable serialization and atomic directory publication without replacement."""

import csv
import json
import os
import shutil
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from pipeline.errors import PipelineError


def write_json(path: Path, data) -> None:
    try:
        text = json.dumps(data, sort_keys=True, ensure_ascii=False,
                          allow_nan=False, separators=(",", ":"))
    except (ValueError, TypeError) as exc:
        raise PipelineError(2, "invalid_json_output", path.name) from exc
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(text + "\n")


def write_csv(path: Path, fields, rows) -> None:
    columns = tuple(fields)
    keys = set(columns)
    if not keys or len(keys) != len(columns):
        raise PipelineError(2, "invalid_columns", path.name)
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            if row.keys() != keys or any(
                value is not None and not isinstance(value, (str, int))
                for value in row.values()
            ):
                raise PipelineError(2, "invalid_csv_row", path.name)
            writer.writerow(row)


def _rename_new(staging: Path, target: Path) -> None:
    if os.name == "nt":
        # Windows rename fails even when the existing directory is empty.
        staging.rename(target)
    elif sys.platform == "linux":
        # POSIX rename alone can silently replace an empty destination.
        import ctypes
        libc = ctypes.CDLL(None, use_errno=True)
        if not hasattr(libc, "renameat2"):
            raise PipelineError(5, "no_exclusive_rename")
        at_fdcwd, noreplace = -100, 1
        if libc.renameat2(at_fdcwd, os.fsencode(staging), at_fdcwd,
                          os.fsencode(target), noreplace):
            err = ctypes.get_errno()
            raise OSError(err, os.strerror(err))
    else:
        raise PipelineError(5, "no_exclusive_rename")


@contextmanager
def publish(target: Path):
    """Expose a complete directory in one step, or remove only our staging area."""
    staging = None
    try:
        if os.path.lexists(target):
            raise PipelineError(5, "version_exists", target.name)
        target.parent.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(dir=target.parent, prefix=".pipeline-"))
        yield staging
        _rename_new(staging, target)
        staging = None
    except FileExistsError as exc:
        raise PipelineError(5, "version_exists", target.name) from exc
    except OSError as exc:
        raise PipelineError(5, "write_failed", target.name) from exc
    finally:
        if staging is not None:
            shutil.rmtree(staging)


def save_failure(target: Path, error: PipelineError) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    path = target.with_name(f"{target.name}.failure-{uuid4().hex}.json")
    write_json(path, {"code": error.code, "reason": error.reason, "context": error.context})
    return path
