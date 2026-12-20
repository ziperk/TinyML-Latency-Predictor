"""Archive one closed ESP-IDF monitor file. No serial access."""
import argparse
import re
from pathlib import Path

from config_id import ROOT, canonical, digest, load
from control import RAW
from summary import read_run, stats


def archive(run, source):
    if not re.fullmatch(r"esp32-01-[1-9]\d*", run):
        raise ValueError("invalid run")
    if (RAW/"attempts.txt").read_text(encoding="ascii").splitlines()[-1] != run:
        raise ValueError("not the last registered attempt")
    folder = RAW/run
    build = load(RAW/"build.json")
    record = {k: build[k] for k in ("exp", "config_id", "protocol_id", "build_id")}
    record["run"] = run
    raw = source.read_bytes()
    registry = canonical(dict(started=True, prompt=record, sha256=digest(raw)))
    for name, data in (("serial.log", raw), ("registry.json", registry)):
        with (folder/name).open("xb") as file:
            file.write(data)
    for path in (ROOT/"config/control/config.json", ROOT/"config/control/experiment.json",
                 source.parent/"sdkconfig"):
        with (folder/path.name).open("xb") as file:
            file.write(path.read_bytes())
    report, diag = read_run(folder, build)
    print(run, digest(raw), stats(report["values"]["control"]), diag["span_us"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run")
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    archive(args.run, args.source)
