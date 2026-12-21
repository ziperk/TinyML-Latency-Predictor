"""Exercise three transport faults on temporary copies of a saved pilot."""
import json
import sys
import tempfile
from pathlib import Path

from check_log import validate
from config_id import digest, load, ROOT


def check_copies(folder):
    source = folder / "serial.log"
    raw = source.read_bytes()
    reg = json.loads((folder / "registry.json").read_bytes())
    if digest(raw) != reg["sha256"]:
        raise ValueError("checksum")
    ref = json.loads((ROOT / "model/reference.json").read_bytes())
    args = (load(folder / "config.json"), load(folder / "experiment.json"),
            reg["prompt"], ref["expected"], reg.get("d"))
    validate(raw.decode(), *args)
    lines = raw.splitlines(keepends=True)
    i = next(i for i, line in enumerate(lines) if b'"kind":"sample"' in line
             and b'"phase":"control"' in line)
    with tempfile.TemporaryDirectory() as tmp:
        for name, copy in (("loss", lines[:i]+lines[i+1:]),
                           ("duplicate", lines[:i+1]+lines[i:]),
                           ("truncated", lines[:i])):
            path = Path(tmp) / name
            path.write_bytes(b"".join(copy))
            try:
                validate(path.read_bytes().decode(), *args)
            except ValueError as error:
                print(name, "rejected", error)
            else:
                raise RuntimeError(f"accepted {name}")
    if source.read_bytes() != raw:
        raise RuntimeError("source changed")


if __name__ == "__main__":
    check_copies(Path(sys.argv[1]))
