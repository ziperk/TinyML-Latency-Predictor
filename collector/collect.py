"""Start a TML3 pilot and archive bytes before parsing them."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import platform
import re
import subprocess
import sys
import time
from uuid import uuid4

from protocol import ROOT, READY, LEVELS, decode, replay, require


def now():
    return datetime.now(timezone.utc).isoformat()


def acquire(connect, root, metadata, idle=10, timeout=180):
    folder = root/uuid4().hex
    folder.mkdir(parents=True, exist_ok=False)
    log = folder/"serial.log"
    meta = dict(metadata, series=folder.name, started=now(), status="failed", reason="interrupted")
    device = None
    try:
        with log.open("xb", buffering=0) as raw:
            device = connect()
            start = last = time.monotonic()
            pending = bytearray()
            while True:
                t = time.monotonic()
                if t-start > timeout or t-last > idle:
                    raise TimeoutError("serial timeout")
                chunk = device.read(1)
                if not chunk:
                    continue
                raw.write(chunk)
                last = time.monotonic()
                pending.extend(chunk)
                require(len(pending) <= 4096, "oversize line")
                if not pending.endswith(b"\n"):
                    continue
                line = bytes(pending)
                pending.clear()
                if "device_run" not in meta:
                    require(not line.startswith((b"FAIL", b"TML3 ", b"READY ")), "unexpected boot")
                    if not line.startswith(b"READY3"):
                        continue
                    match = READY.fullmatch(line)
                    require(match and match[2].decode() == meta["build_id"], "wrong firmware")
                    meta["device_run"] = match[1].decode()
                    device.write(b"G")
                elif decode(line).get("kind") == "end":
                    break
        replay(log.read_bytes(), meta)
        meta.update(status="complete", reason=None)
    except Exception as exc:
        meta["reason"] = f"{type(exc).__name__}: {exc}"
    finally:
        try:
            if device and hasattr(device, "close"):
                device.close()
        finally:
            meta.update(finished=now(), sha256=sha256(log.read_bytes()).hexdigest())
            with (folder/"manifest.json").open("x", encoding="utf-8") as file:
                json.dump(meta, file, ensure_ascii=False, indent=2, sort_keys=True)
    return folder


def connect(port):
    import serial
    dev = serial.Serial(port, 115200, timeout=.2, write_timeout=1)
    try:
        dev.dtr = False
        dev.rts = True
        time.sleep(.12)
        dev.reset_input_buffer()
        dev.rts = False
        return dev
    except BaseException:
        dev.close()
        raise


def metadata(port, exp, budget):
    import serial
    fw = ROOT/"firmware"
    build = fw/"build-003"
    files = [build/name for name in ("tinyml_control.elf", "tinyml_control.bin", "sdkconfig")]
    files += [fw/"dependencies.lock", fw/"model/reference.json", fw/"model/input.bin",
              fw/"model/micro_speech_quantized.tflite", fw/"main/CMakeLists.txt",
              ROOT/"specs/003-freertos-collector/plan.md", ROOT/"collector/requirements.txt"]
    files += sorted((fw/"main").glob("*.cpp")) + sorted((fw/"main").glob("*.h"))
    files += sorted((ROOT/"collector").glob("*.py"))
    hashes = {p.relative_to(ROOT).as_posix(): sha256(p.read_bytes()).hexdigest() for p in files}
    elf = hashes["firmware/build-003/tinyml_control.elf"]
    require((build/"tinyml_control.bin").read_bytes()[176:208].hex() == elf, "ELF mismatch")
    git = lambda *args: subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()
    return dict(exp=exp, version="TML3-v1", build_id=elf, hashes=hashes, command=sys.argv,
                revision=git("rev-parse", "HEAD"), dirty=bool(git("status", "--porcelain")),
                python=platform.python_version(), pyserial=serial.VERSION, seed=None,
                port=port, baud=115200, board="esp32-01", idf="5.5.6", cpu_mhz=160,
                pm=False, core=1, priorities=[2, 3], tick_hz=100, busy_us=LEVELS,
                budget_us=budget, budget_source="illustrative" if budget else None)


if __name__ == "__main__":
    import report
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True)
    parser.add_argument("--exp", required=True, type=str)
    parser.add_argument("--budget-us", type=int)
    args = parser.parse_args()
    if not re.fullmatch("load-[a-z0-9-]{1,48}", args.exp) or (
            args.budget_us is not None and args.budget_us <= 0):
        parser.error("use load-<name> and a positive budget")
    meta = metadata(args.port, args.exp, args.budget_us)
    folder = acquire(lambda: connect(args.port), ROOT/"data/raw"/args.exp, meta)
    print(folder)
    saved = json.loads((folder/"manifest.json").read_bytes())
    if saved["status"] != "complete":
        sys.exit(saved["reason"])
    report.publish(folder)
