"""Audit the three registered TML3 attempts independently of table publication."""

from collections import Counter
from dataclasses import dataclass, field
from datetime import timedelta

from pipeline.dataset.storage import publish, write_csv, write_json
from pipeline.errors import PipelineError
from pipeline.ingest.registry import ROOT, read_entries, validate_links, verify_entry
from pipeline.ingest.tml3 import parse
from pipeline.validate.selection import decision, select

ARCHIVE_PATH = ROOT / "pipeline/registries/pilot-003.json"
ATTEMPT_FIELDS = (
    "exp series device_run purpose group_id retry_of manifest manifest_sha256 "
    "log_sha256 started finished elapsed_us collector_status decision reason "
    "expected_records records partial_line expected_calls samples warmups working selected"
).split()
EXCLUSION_FIELDS = (
    "version exp series seq purpose scope code line evidence expert_decision expert_date"
).split()


@dataclass
class Audit:
    attempts: list = field(default_factory=list)
    exclusions: list = field(default_factory=list)
    roles: dict = field(default_factory=dict)
    selected: list = field(default_factory=list)
    errors: list = field(default_factory=list)

    def write(self, directory):
        write_csv(directory / "attempts.csv", ATTEMPT_FIELDS, self.attempts)
        write_csv(directory / "exclusions.csv", EXCLUSION_FIELDS, self.exclusions)


def distribution(samples):
    levels = Counter(str(s.row["busy_us"]) for s in samples)
    # A phase boundary is known, but TML3 has no timestamped change events.
    phases = list({s.phase: s.row["busy_us"] for s in samples}.values())
    pairs = list(zip(phases, phases[1:]))
    return dict(levels_us=dict(levels), phase_up=sum(a < b for a, b in pairs),
                phase_down=sum(a > b for a, b in pairs), inside=None, between=None)


def _ratio(n, d):
    return dict(numerator=n, denominator=d) if d else None


def _summarize(row, stream, selected):
    elapsed = row["elapsed_us"]
    actual = row["records"]
    working = row["working"]
    return dict(
        attempts=1, elapsed_us=elapsed, rejected=_ratio(int(row["decision"] == "rejected"), 1),
        expected_records=56, records=actual, lost_records=56-actual if actual is not None else None,
        loss=_ratio(56-actual, 56) if actual is not None else None,
        working=working, selected=len(selected),
        working_per_second=_ratio(working*1_000_000, elapsed) if working is not None else None,
        selected_per_second=_ratio(len(selected)*1_000_000, elapsed),
        before=distribution(stream.samples) if stream else None,
        working_before=distribution([s for s in stream.samples if not s.row["warmup"]])
        if stream else None,
        after=distribution(selected),
    )


def inspect_archive(registry, version):
    entries = read_entries(registry)
    # This release has exactly one attempt per role. Do not accept re-labelled,
    # missing or re-hashed inputs as a new version of the historical pilot.
    if entries != read_entries(ARCHIVE_PATH):
        raise PipelineError(3, "archive_registry_mismatch")
    result = Audit()
    verified = []
    for entry in entries:
        row = {k: entry.get(k) for k in ATTEMPT_FIELDS}
        row.update(expected_records=56, expected_calls=50, selected=0)
        stream, chosen = None, []
        try:
            attempt = verify_entry(entry)
            verified.append(attempt)
            row.update(started=attempt.started.isoformat(), finished=attempt.finished.isoformat(),
                       elapsed_us=(attempt.finished-attempt.started)//timedelta(microseconds=1),
                       log_sha256=attempt.manifest["sha256"],
                       collector_status=attempt.manifest["status"])
            stream = parse(attempt, attempt.read_log())
            chosen, excluded = select(attempt, stream, version)
            result.exclusions.extend(excluded)
            warmups = sum(s.row["warmup"] for s in stream.samples)
            row.update(records=stream.records, partial_line=stream.partial_line,
                       samples=len(stream.samples), warmups=warmups,
                       working=len(stream.samples)-warmups, selected=len(chosen),
                       decision="rejected" if stream.partial_line else "eligible",
                       reason=attempt.reason if stream.partial_line else None)
            if chosen:
                result.selected.append((attempt, chosen))
        except PipelineError as exc:
            row.update(decision="review" if exc.code == 4 or exc.reason == "configuration"
                       else "rejected", reason=exc.reason)
            result.errors.append(exc)
            result.exclusions.append(decision(entry, version, exc.reason, exc.context))
        result.attempts.append(row)
        result.roles[entry["purpose"]] = _summarize(row, stream, chosen)
    if not result.errors:
        validate_links(verified)
    result.attempts.sort(key=lambda r: (r["started"] or "~", r["exp"], r["series"]))
    return result


def audit(registry, out):
    result = inspect_archive(registry, "audit-003-v1")
    with publish(out) as staging:
        result.write(staging)
        write_json(staging / "audit.json", dict(
            roles=result.roles, events_observed=False, valid=not result.errors,
            compatibility={"46-48": "historical_only_missing_cpu_windows_and_schedule",
                           "external": "no_comparable_source_supplied"},
        ))
    if result.errors:
        raise result.errors[0]
