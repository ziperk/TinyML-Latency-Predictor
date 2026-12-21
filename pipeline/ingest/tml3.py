"""Trace verified TML3 records back to physical lines of the original log."""

from dataclasses import dataclass

from collector import protocol
from pipeline.errors import PipelineError
from pipeline.validate.timing import validate_conditions, validate_records


@dataclass(frozen=True)
class Sample:
    line: int
    phase: int
    row: dict
    cost: dict

    @property
    def y_us(self):
        return self.row["end"] - self.row["start"]


@dataclass(frozen=True)
class Stream:
    samples: list[Sample]
    records: int
    partial_line: int | None


def parse(attempt, raw: bytes) -> Stream:
    validate_conditions(attempt)
    lines = raw.splitlines(keepends=True)
    series = attempt.entry["series"]
    interrupted = attempt.entry["purpose"] == "fault"
    if interrupted != (attempt.manifest["status"] == "failed"):
        raise PipelineError(3, "unexpected_status", series)
    ready = [i for i, line in enumerate(lines) if line.startswith(b"READY3 ")]
    if len(ready) != 1:
        raise PipelineError(3, "ready_count", series)
    match = protocol.READY.fullmatch(lines[ready[0]])
    if not match or match.groups() != (attempt.entry["device_run"].encode(),
                                       attempt.entry["build_id"].encode()):
        raise PipelineError(3, "ready_identity", series)
    partial = None
    if interrupted:
        if not lines[-1].startswith(b'TML3 {"kind":"sample","seq":2,') or lines[-1].endswith(b"\n"):
            raise PipelineError(3, "unexpected_fault", series)
        partial = len(lines)
        lines.pop()
    start = ready[0] + 1
    rows = []
    for number, line in enumerate(lines[start:], start+1):
        try:
            rows.append(protocol.decode(line))
        except ValueError as exc:
            raise PipelineError(3, "record_decode", f"{series}:{number}") from exc
    try:
        validate_records(rows, interrupted=interrupted)
    except ValueError as exc:
        raise PipelineError(3, "invalid_records", f"{series}:{exc}") from exc
    samples = [Sample(start+i+1, i//11+1, row, rows[(i//11)*11])
               for i, row in enumerate(rows) if row["kind"] == "sample"]
    return Stream(samples, len(rows), partial)
