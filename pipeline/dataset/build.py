"""Convert validated archive samples into separate, key-aligned tables."""

import json
from pathlib import PurePosixPath

from pipeline.dataset.storage import write_csv
from pipeline.errors import PipelineError

KEY = ("exp", "series", "seq")
COLUMNS = {
    "calls": "phase profile busy_us pre_start pre_end start end post_end line source log_sha256",
    "features": "pre_cpu pre_duration_us previous_y_us",
    "targets": "y_us",
    "diagnostics": ("output during_cpu during_duration_us before_gap_us after_gap_us "
                    "reads step_us scale_us empty95_us read95_us transition"),
    "changes": "event_seq planned_us applied_us previous_us new_us direction",
}


def tables(result, directory):
    if result.errors:
        raise result.errors[0]
    if len(result.selected) != 1 or len(result.selected[0][1]) != 40:
        raise PipelineError(4, "incomplete_pilot")
    result.write(directory)
    outputs = {name: [] for name in COLUMNS}
    for attempt, samples in result.selected:
        entry = attempt.entry
        source = PurePosixPath(entry["manifest"]).with_name("serial.log").as_posix()
        previous = None
        for sample in samples:
            row = sample.row
            key = dict(exp=entry["exp"], series=entry["series"], seq=row["seq"])
            times = {k: row[k] for k in ("pre_start", "pre_end", "start", "end", "post_end")}
            outputs["calls"].append(dict(
                **key, **times, phase=sample.phase, profile=row["profile"], busy_us=row["busy_us"],
                line=sample.line, source=source, log_sha256=attempt.manifest["sha256"]))
            outputs["features"].append(dict(
                **key, pre_cpu=row["pre_cpu"], pre_duration_us=row["pre_end"]-row["pre_start"],
                previous_y_us=previous))
            outputs["targets"].append(dict(**key, y_us=sample.y_us))
            costs = {k: sample.cost[k] for k in ("step_us", "scale_us", "empty95_us", "read95_us")}
            outputs["diagnostics"].append(dict(
                **key, **costs, output=json.dumps(row["output"], separators=(",", ":")),
                reads=row["reads"], during_cpu=row["during_cpu"],
                during_duration_us=row["post_end"]-row["pre_end"],
                before_gap_us=row["start"]-row["pre_end"], after_gap_us=row["post_end"]-row["end"],
                transition="unknown"))
            previous = sample.y_us

    counts = {"attempts.csv": len(result.attempts), "exclusions.csv": len(result.exclusions)}
    for name, fields in COLUMNS.items():
        key = KEY[:2] if name == "changes" else KEY
        write_csv(directory / f"{name}.csv", (*key, *fields.split()), outputs[name])
        counts[f"{name}.csv"] = len(outputs[name])
    return counts
