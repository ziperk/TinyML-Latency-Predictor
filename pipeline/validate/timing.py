"""TML3 timing and identity checks. All device durations are microseconds."""

import hashlib

from collector import protocol
from pipeline.errors import PipelineError
from pipeline.ingest.registry import ROOT


def validate_conditions(attempt):
    m = attempt.manifest
    expected = dict(version="TML3-v1", board="esp32-01", cpu_mhz=160, pm=False,
                    tick_hz=100, core=1, priorities=[2, 3], busy_us=protocol.LEVELS,
                    baud=115200, idf="5.5.6")
    for field, value in expected.items():
        if type(m.get(field)) is not type(value) or m[field] != value:
            raise PipelineError(3, "configuration", f"{m['series']}:{field}")
    reference = "firmware/model/reference.json"
    hashes = m.get("hashes")
    if (not isinstance(hashes, dict)
            or hashes.get(reference) != hashlib.sha256((ROOT / reference).read_bytes()).hexdigest()
            or hashes.get("firmware/build-003/tinyml_control.elf") != m["build_id"]):
        raise PipelineError(3, "configuration", f"{m['series']}:image_or_reference")


def validate_records(rows, *, interrupted):
    if not interrupted:
        # The collector enforces phase order, scale, costs, output and both
        # CPU windows, including strict non-overlap across phase boundaries.
        protocol.validate(rows)
        return

    # Archive 003 deliberately closed UART during the second warm-up.
    # Require exactly the known evidence, never pad it to a complete run.
    protocol.require(len(rows) == 2, "fault prefix length")
    cost, first = rows
    common = dict(profile="control", busy_us=0)
    protocol.schema(cost, dict(kind="cost", **common),
                    "scale_us step_us empty95_us read95_us")
    protocol.require(980000 <= cost["scale_us"] <= 1020000 and cost["step_us"] == 1, "clock")
    protocol.require(max(cost["empty95_us"], cost["read95_us"]) <= 500, "overhead")
    protocol.schema(first, dict(kind="sample", seq=1, warmup=True, reads=1,
                                output=protocol.OUTPUT, **common),
                    "pre_start pre_end pre_cpu start end post_end during_cpu")
    a, b, t, u, c = (first[k] for k in ("pre_start", "pre_end", "start", "end", "post_end"))
    protocol.require(0 < a < b <= t < u <= c < 2**32 and 35000 <= b-a <= 65000, "order")
    protocol.require(t-b+c-u <= 500 and first["pre_cpu"] == first["during_cpu"] == 0,
                     "control")
    protocol.require(all(type(v) is int for v in first["output"]), "output codes")
