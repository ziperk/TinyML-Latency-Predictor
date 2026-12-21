"""TML3 v1. All device timestamps and CPU counters are microseconds."""
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = json.loads((ROOT/"firmware/model/reference.json").read_bytes())["expected"]
LEVELS = {"control": 0, "constant": 2000, "low1": 1000, "high": 4000, "low2": 1000}
READY = re.compile(rb"READY3 (esp32-01-[1-9][0-9]*) ([a-f0-9]{64})\r?\n")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def unique(items):
    result = dict(items)
    require(len(items) == len(result), "duplicate key")
    return result


def decode(line):
    require(line.startswith(b"TML3 ") and line.endswith(b"\n"), "unexpected or truncated record")
    row = json.loads(line[5:], object_pairs_hook=unique)
    require(isinstance(row, dict), "object expected")
    return row


def schema(row, fixed, numbers):
    keys = numbers.split()
    require(set(row) == set(fixed).union(keys), "fields")
    for k, v in fixed.items():
        require(type(row[k]) is type(v) and row[k] == v, k)
    for k in keys:
        require(type(row[k]) is int and row[k] >= 0, k)


def validate(rows):
    require(len(rows) == 56, "record count")
    result = []
    last = 0
    for p, (name, level) in enumerate(LEVELS.items()):
        group = rows[p*11:p*11+11]
        cost = group[0]
        common = dict(profile=name, busy_us=level)
        schema(cost, dict(kind="cost", **common), "scale_us step_us empty95_us read95_us")
        require(980000 <= cost["scale_us"] <= 1020000 and cost["step_us"] == 1, "clock")
        require(max(cost["empty95_us"], cost["read95_us"]) <= 500, "overhead")
        for i, row in enumerate(group[1:]):
            schema(row, dict(kind="sample", seq=p*10+i+1, warmup=i < 2, reads=1+i%2,
                             output=OUTPUT, **common),
                   "pre_start pre_end pre_cpu start end post_end during_cpu")
            require(all(type(v) is int for v in row["output"]), "output codes")
            a, b, t, u, c = (row[k] for k in ("pre_start", "pre_end", "start", "end", "post_end"))
            require(last < a < b <= t < u <= c < 2**32 and 35000 <= b-a <= 65000, "order")
            require(t-b+c-u <= 500, "edge uncertainty")
            require(row["pre_cpu"] <= b-a and row["during_cpu"] <= c-b, "activity")
            require(level or row["pre_cpu"] == row["during_cpu"] == 0, "control")
            last = c
            if i >= 2:
                result.append(dict(row, elapsed_us=u-t, before_pct=100*row["pre_cpu"]/(b-a),
                                   diagnostic_pct=100*row["during_cpu"]/(c-b)))
    schema(rows[-1], dict(kind="end", count=50), "")
    return result


def replay(raw, manifest):
    lines = raw.splitlines(keepends=True)
    ready = [i for i, line in enumerate(lines) if line.startswith(b"READY3 ")]
    require(len(ready) == 1, "missing or repeated READY3")
    match = READY.fullmatch(lines[ready[0]])
    require(match and match[1].decode() == manifest["device_run"]
            and match[2].decode() == manifest["build_id"], "wrong device or image")
    rows = [decode(line) for line in lines[ready[0]+1:]]
    return validate(rows), rows[::11][:5]
