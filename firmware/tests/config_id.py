"""Canonical ASCII passports."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(obj):
    def check(x):
        if type(x) is dict:
            for k, v in x.items():
                if type(k) is not str:
                    raise ValueError(k)
                check(k)
                check(v)
        elif type(x) is list:
            for v in x:
                check(v)
        elif type(x) not in (int, bool) and not (type(x) is str and x.isascii()):
            raise ValueError(x)
    check(obj)
    return json.dumps(obj, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode()


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key")
    return result


def load(path):
    data = path.read_bytes()
    obj = json.loads(data, object_pairs_hook=unique)
    if canonical(obj) != data:
        raise ValueError(path)
    return obj


def passports(sdk, variant, chosen=None):
    prefix = "q20-" if variant.startswith("q20-") else "p20-"
    variant = variant.removeprefix(prefix)
    rules = ROOT/"docs/pilot.md"
    if prefix == "q20-":
        if digest(rules.read_bytes()) != "f96c2b4dccfe153be8ca5f896e45901152f16c189538494f647219a57e6d75a5":
            raise ValueError("pilot v1")
        rules = ROOT/"docs/pilot-v2.md"
    settings = set(sdk.read_text().splitlines())
    for item in ("IDF_TARGET=\"esp32\" ESP_DEFAULT_CPU_FREQ_MHZ=160 FREERTOS_HZ=100 "
                 "ESP_CONSOLE_UART_BAUDRATE=115200 ESP_CONSOLE_UART_DEFAULT=y "
                 "COMPILER_OPTIMIZATION_PERF=y FREERTOS_USE_TRACE_FACILITY=y "
                 "FREERTOS_VTASKLIST_INCLUDE_COREID=y FREERTOS_GENERATE_RUN_TIME_STATS=y "
                 "FREERTOS_RUN_TIME_STATS_USING_ESP_TIMER=y ESP_TASK_WDT_TIMEOUT_S=5 "
                 "ESP_TASK_WDT_EN=y").split():
        if "CONFIG_"+item not in settings:
            raise ValueError(item)
    for item in ("FREERTOS_SMP", "FREERTOS_UNICORE", "PM_ENABLE", "ESP_TFLITE_MICRO_USE_ESP_NN"):
        if f"CONFIG_{item}=y" in settings:
            raise ValueError(item)
    lock = digest((ROOT/"dependencies.lock").read_bytes())
    if lock != "42c5b5df3c8fb5984c97b3ef14d97a4df8771939b49a10e5831b0caa22260f64":
        raise ValueError("dependencies.lock")
    ref = (ROOT/"model/reference.json").read_bytes()
    ids = json.loads(ref)
    if variant not in ("s", "t", "b2", "b4", "a", "p", "x", "c"):
        raise ValueError(variant)
    extended = variant in ("a", "p", "x", "c")
    if extended and (type(chosen) is not int or chosen not in (1, 2, 4)):
        raise ValueError("specify the last safe block size")
    size = int(variant[1]) if variant.startswith("b") else (chosen if extended else 1)
    cfg = dict(board_id="esp32-01", model_id=ids["model_id"], input_id=ids["input_id"],
               reference_id=digest(ref), sdkconfig=digest(sdk.read_bytes()), lock=lock,
               idf="5.5.6", tflm="1.4.4", esp_nn="1.6.0", kernels="reference",
               optimization="perf", cpu_hz=160000000, pm=False, power="USB",
               freertos="IDF-dual", tick_hz=100, core=1, priority=2, manager_priority=1,
               timer="esp_timer_get_time", observation={"x": "snapshots", "c": "counters"}.get(
                   variant, "standard"), block_size=size, pause_ticks=2 if variant == "p" else 1,
               baud=115200, transport="UART0-8N1-drain", reads=2002 if variant == "t" else 1001,
               expected=dict(empty=2000 if variant == "t" else 1000, warmup=300,
                             control=1600 if extended else 400))
    exp = dict(exp=prefix+variant, mode="pilot", protocol_id=digest(rules.read_bytes()))
    return cfg, exp


if __name__ == "__main__":
    sdk = Path(sys.argv[1])
    folder = ROOT/"config"
    folder.mkdir(exist_ok=True)
    names = [folder/"config.json", folder/"experiment.json"]
    if sys.argv[2] == "--prepare":
        chosen = int(sys.argv[4]) if len(sys.argv) > 4 else None
        for path, obj in zip(names, passports(sdk, sys.argv[3], chosen)):
            path.write_bytes(canonical(obj))
    else:
        c, p = map(load, names)
        expected = passports(sdk, p["exp"].removeprefix("p20-"), c["block_size"])
        if tuple(map(canonical, (c, p))) != tuple(map(canonical, expected)):
            raise ValueError("passport mismatch")
        cid = digest(canonical(c))
        fields = [p["exp"], p["protocol_id"], cid, c["board_id"], c["model_id"],
                  c["input_id"], c["reference_id"], c["observation"]]
        counts = [c["expected"][k] for k in ("empty", "warmup", "control")]
        source = "constexpr Config cfg = {"+",".join(map(json.dumps, fields))
        source += ",{"+",".join(map(str, counts))+"},"
        source += f'{c["block_size"]},{c["pause_ticks"]},{c["reads"]}'+"};\n"
        Path(sys.argv[2]).write_text(source, encoding="ascii")
        print(cid)
