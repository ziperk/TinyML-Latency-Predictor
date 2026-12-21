"""Keep a versioned decision trail without filtering by measured latency."""

from pipeline.errors import PipelineError
from pipeline.ingest.registry import ARCHIVE


def decision(entry, version, code, evidence, *, line=None, seq=None):
    return dict(version=version, exp=entry["exp"], series=entry["series"], seq=seq,
                purpose=entry["purpose"], scope="attempt" if seq is None else "call",
                code=code, line=line, evidence=evidence, expert_decision=None,
                expert_date=None)


def select(attempt, stream, version):
    entry = attempt.entry
    if (entry["source"] != "hardware"
            or ARCHIVE.get(entry["device_run"]) != (entry["exp"], entry["purpose"])):
        raise PipelineError(4, "review_required", entry["series"])
    if stream.partial_line is not None:
        return [], [decision(entry, version, "incomplete", attempt.reason,
                             line=stream.partial_line)]
    if entry["purpose"] != "pilot":
        return [], [decision(entry, version, "purpose", entry["purpose"])]
    chosen, excluded = [], []
    for sample in stream.samples:
        if sample.row["warmup"]:
            excluded.append(decision(entry, version, "warmup", "sample.warmup",
                                     line=sample.line, seq=sample.row["seq"]))
        else:
            chosen.append(sample)
    return chosen, excluded
