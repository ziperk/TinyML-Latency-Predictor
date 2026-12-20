"""Offline US4 control validation. Never opens a serial port."""
import json
import re
import sys
from pathlib import Path
from check_log import quantile, require, validate
from config_id import ROOT, digest, load, unique
from control import CID, EXPERIMENT, RAW, checked
from pilot import diagnostics

K, N, LINES = 3, 1600, 4356
D = 25281.8


def ratio(a, b):
    return a/b if b else None


def stats(values):
    require(bool(values), "empty series")
    q1, median, q3, p95 = (quantile(values, p) for p in (25, 50, 75, 95))
    return dict(n=len(values), q1=q1, median=median, q3=q3, p95=p95,
                iqr=q3-q1, max=max(values))


def decide(series, r50=D/2, r95=D/2):
    result = {"pass": len(series) == K}
    for key, limit in (("median", r50), ("p95", r95)):
        v = [row[key] for row in series]
        result[key] = max(v)-min(v) if len(v) == K else None
        result[key+"_pass"] = result[key] is not None and result[key] <= limit
        result["pass"] &= result[key+"_pass"]
    return result


def check_order(attempts, actual):
    require(len(attempts) == K and attempts == actual, "attempt count/order")
    require(all(re.fullmatch(r"esp32-01-[1-9]\d*", name) for name in attempts), "run")
    numbers = [int(name.split("-")[-1]) for name in attempts]
    require(numbers == sorted(set(numbers)), "reused run")


def audit(record, expected):
    require(record == expected and record["mode"] == "control", "identity mismatch")


def missing(raw, expected):
    seen = set()
    for line in raw.splitlines():
        if line.startswith(b"TML1 "):
            try:
                obj = json.loads(line[5:], object_pairs_hook=unique)
            except ValueError:
                continue
            number = obj.get("line") if isinstance(obj, dict) else None
            if type(number) is int and 1 <= number <= expected:
                seen.add(number)
    return expected-len(seen)


def read_run(folder, build):
    c = checked(folder, folder/"sdkconfig")
    p = load(folder/"experiment.json")
    raw = (folder/"serial.log").read_bytes()
    reg = json.loads((folder/"registry.json").read_bytes(), object_pairs_hook=unique)
    require(reg["started"] is True and reg["sha256"] == digest(raw), "checksum or S")
    record = reg["prompt"]
    require(record["run"] == folder.name and folder.parent.name == p["exp"], "wrong path")
    audit(dict(p, config_id=record["config_id"], build_id=record["build_id"]),
          dict(EXPERIMENT, config_id=CID, build_id=build["build_id"]))
    text = raw.decode()
    prompt = "READY "+" ".join(f"{key}={record[key]}" for key in
                              ("exp", "run", "config_id", "protocol_id", "build_id"))
    require([l for l in text.splitlines() if l.startswith("READY ")] == [prompt]
            and prompt in text.split("TML1 ")[0], "READY")
    ref = (ROOT/"model/reference.json").read_bytes()
    require(digest(ref) == c["reference_id"], "reference")
    r = validate(text, c, p, record, json.loads(ref)["expected"], D)
    require(r["lines"] == LINES and len(r["values"]["control"]) == N, "counts")
    require(r["timer"] and r["warmup"], "clock or warmup")
    diag = diagnostics(folder, r)
    require(diag["last_us"] < 1800_000_000, "time limit")
    return r, diag


def verify_manifest(root, manifest):
    expected = {}
    for line in manifest.read_text(encoding="utf-8").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        if match:
            checksum, name = match.groups()
            require(name not in expected, "duplicate manifest entry")
            expected[name] = checksum
    actual = {p.relative_to(root).as_posix(): digest(p.read_bytes())
              for p in root.rglob("*") if p.is_file()}
    require(bool(expected) and expected == actual, "archive checksum or file list")


def evaluate(root=RAW):
    manifest = root.resolve().parents[1]/"derived"/("us4-"+root.name)/"manifest.md"
    if manifest.exists():
        verify_manifest(root, manifest)
    build = load(root/"build.json")
    audit({k: build[k] for k in (*EXPERIMENT, "config_id")}, dict(EXPERIMENT, config_id=CID))
    for key in ("image_id", "build_id"):
        require(re.fullmatch("[a-f0-9]{64}", build[key]), key)
    attempts = (root/"attempts.txt").read_text(encoding="ascii").splitlines()
    actual = sorted([d.name for d in root.iterdir() if d.is_dir() and
                     d.name.startswith("esp32-01-")], key=lambda s: int(s.split("-")[-1]))
    errors, rows, values = [], [], []
    try:
        check_order(attempts, actual)
    except ValueError as exc:
        errors.append(str(exc))
    lost = failed = total_us = 0
    for name in attempts:
        require(re.fullmatch(r"esp32-01-[1-9]\d*", name), "unsafe run name")
        folder = root/name
        log = folder/"serial.log"
        lost += missing(log.read_bytes() if log.exists() else b"", LINES)
        try:
            r, diag = read_run(folder, build)
        except (ValueError, KeyError, TypeError, OSError, IndexError) as exc:
            failed += 1
            errors.append(f"{name}: {exc}")
            continue
        total_us += diag["last_us"]
        x = r["values"]["control"]
        values.append(x)
        rows.append(dict(run=name, **stats(x), h=r["h"], E=r["E"], **diag))
    if total_us > 7200_000_000:
        errors.append("total time")
    decision = decide(rows)
    if len(rows) == K:
        for metric in ("median", "p95"):
            if not decision[metric+"_pass"]:
                errors.append(metric+" spread")
    decision["pass"] &= not errors
    return dict(exp=EXPERIMENT["exp"], attempts=attempts, series=rows,
                failed=failed, failure_rate=ratio(failed, len(attempts)), missing=lost,
                loss_rate=ratio(lost, len(attempts)*LINES), errors=errors,
                decision=decision), values


if __name__ == "__main__":
    try:
        report, _ = evaluate(Path(sys.argv[1]) if len(sys.argv) > 1 else RAW)
    except (ValueError, KeyError, TypeError, OSError, IndexError) as exc:
        report = {"decision": {"pass": False}, "errors": [str(exc)]}
    print(json.dumps(report, indent=2))
    sys.exit(0 if report["decision"]["pass"] else 1)
