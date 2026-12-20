"""Offline US3 analysis of the pre-registered q20 pilot."""
import json
import re
from check_log import check_folder, grow, quantile, require
from config_id import ROOT, load

RAW = ROOT.parent/"data/raw"


def metrics(values):
    return [quantile(values, p) for p in (50, 95)]


def drift(pairs):
    return [max(column)-min(column) for column in zip(*pairs)]


def compare(a, b):
    return drift([metrics(r["values"]["control"])+metrics(r["first"]) for r in (a, b)])


def expansion(values):
    require(len(values) == 1600, "incomplete series")
    points = [metrics(values[:n]) for n in (400, 800, 1600)]
    return [drift(points[:2]), drift(points[1:])]


def can_double(r, size):
    state = r["after"]
    return grow(size, state["largest_bytes"], state["free_bytes"], state["min_free_bytes"],
                state["stack_free_bytes"], 0, r["longest"], False)


def diagnostics(folder, report):
    """Check device-side diagnostics emitted after the TML1 end record."""
    raw = (folder/"serial.log").read_bytes()
    costs = re.findall(rb"^Costs scale_us=(\d+) snapshots_us=(\d+) counters_us=(\d+)\r?$",
                       raw, re.MULTILINE)
    require(len(costs) == 1, "missing or repeated cost report")
    scale, snapshots, counters = map(int, costs[0])
    require(980000 <= scale <= 1020000 and snapshots > 0 and counters > 0, "costs")
    windows = report["windows"]
    return dict(scale_us=scale, snapshots_us=snapshots, counters_us=counters,
                last_us=windows[-1]["end_us"],
                span_us=windows[-1]["end_us"]-windows[0]["start_us"],
                first=metrics(report["first"]), all_calls=metrics(report["values"]["control"]),
                warmup=report["groups"], max_window_us=report["longest"],
                residuals=report["background"])


def summarize():
    folders = sorted(RAW.glob("q20-*/esp32-01-*"), key=lambda f: int(f.name.split("-")[-1]))
    runs = [int(f.name.split("-")[-1]) for f in folders]
    require(runs == sorted(set(runs)), "reused run")
    configs = [load(f/"config.json") for f in folders]
    records = [json.loads((f/"registry.json").read_bytes()) for f in folders]
    reports = [check_folder(f) for f in folders]
    details = {n: diagnostics(f, r) for n, f, r in zip(runs, folders, reports)}
    scout, timer, two = reports[:3]
    d = scout["M"]/10
    require(can_double(scout, 1) and can_double(timer, 1), "unsafe growth")
    size = 4 if can_double(two, 2) else 2
    variants = ["s", "t", "b2"] + (["b4"] if size == 4 else [])
    offset = len(variants)
    variants += list("appa" "axxa" "acca")
    require([f.parent.name for f in folders] == ["q20-"+v for v in variants], "order")
    for v in set(variants):
        builds = {r["prompt"]["build_id"] for k, r in zip(variants, records) if k == v}
        require(len(builds) == 1, "changed build")
    require(all(c["block_size"] == size for c in configs[offset:]), "wrong block")
    checks = [all(r["timer"] and r["warmup"] for r in reports),
              all(row["last_us"] < 1800_000_000 for row in details.values()),
              sum(row["last_us"] for row in details.values()) < 28800_000_000,
              max(abs(timer[k]-scout[k]) for k in ("h", "E"))*4 <= d]
    pairs = []
    for i in range(offset, len(reports), 2):
        changes = compare(*reports[i:i+2])
        pairs.append([runs[i], runs[i+1], *changes])
        checks.append(4*max(changes) <= d)
    baselines = []
    extensions = []
    for n, v, r in zip(runs, variants, reports):
        if v == "a":
            values = r["values"]["control"]
            changes = expansion(values)
            extensions.append([n, *[metrics(values[:k]) for k in (400, 800, 1600)], changes])
            checks.append(all(4*max(change) <= d for change in changes))
            baselines.append(metrics(values))
    spread = drift(baselines)
    checks.append(2*max(spread) <= d)
    return dict(runs=runs, d=d, size=size, pairs=pairs, extensions=extensions, spread=spread,
                lines=sum(r["lines"] for r in reports), eligible=all(checks), details=details)


if __name__ == "__main__":
    print(json.dumps(summarize(), indent=2))
