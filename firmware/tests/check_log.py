"""Validate a previously saved TML1 stream without port access."""
import json
import sys
from pathlib import Path
from config_id import canonical, digest, unique, load, passports, ROOT


def require(ok, label):
    if not ok:
        raise ValueError(label)


def reservation(started, begin):
    if not started:
        return "cancelled"
    return "started" if begin else "incomplete"


def quantile(values, p):
    return sorted(values)[(len(values)*p-1)//100]


def groups(values):
    return [[quantile(values[i:i+100], p) for p in (50, 95)]
            for i in range(0, len(values), 100)]


def stable(values, d):
    return len(values) == 300 and all(2*(max(q)-min(q)) <= d for q in zip(*groups(values)))


def budget(m, h, e, d):
    return m > 0 and h > 0 and e >= 0 and 40*max(h, e) <= m and 4*max(h, e) <= d


def grow(block, largest, free, minimum, stack, extra, longest, errors):
    return (not errors and block*2 <= 4 and largest >= extra and free-extra >= 65536
            and minimum >= 65536 and stack >= 2048 and 2*longest < 1000000)


def parse(text):
    rows = []
    for line in text.split("\n")[:-1]:
        if line.startswith("TML1 "):
            row = json.loads(line[5:], object_pairs_hook=unique)
            require(type(row) is dict, "object")
            rows.append(row)
        elif (rows and rows[-1].get("kind") != "end") or "TML" in line or '"kind"' in line:
            raise ValueError("unexpected console line")
    require(text.endswith("\n"), "truncated")
    return rows


def validate(text, c, p, registry, output, d=None):
    rows = parse(text)
    run = registry["run"]
    number = run.removeprefix(c["board_id"]+"-")
    require(number.isascii() and number.isdigit() and 0 < int(number) < 2**32
            and run == f"{c['board_id']}-{int(number)}", "run")
    require(registry == dict(exp=p["exp"], protocol_id=p["protocol_id"],
                             config_id=digest(canonical(c)), run=run,
                             build_id=registry["build_id"]), "registry")
    index = 0

    def take(kind, fields="", **fixed):
        nonlocal index
        index += 1
        require(index <= len(rows), f"missing {kind}")
        row = rows[index-1]
        fixed.update(v=1, kind=kind, exp=p["exp"], run=run, line=index)
        require(set(row) == set(fixed) | set(fields.split()), f"schema {index}")
        for key, value in fixed.items():
            require(json.dumps(row[key], sort_keys=True) == json.dumps(value, sort_keys=True),
                    f"{index} {key}")
        return row

    def integer(x, low=0, high=2**32-1):
        require(type(x) is int and low <= x <= high, f"{index} integer {x}")
        return x

    keys = "board_id model_id input_id reference_id expected block_size pause_ticks baud"
    begin = take("begin", "reset_reason", mode=p["mode"], **{k: c[k] for k in keys.split()},
                 **{k: v for k, v in registry.items() if k not in ("exp", "run")})
    integer(begin["reset_reason"])
    for key in "board_id model_id input_id reference_id exp run build_id config_id protocol_id".split():
        require(type(begin[key]) is str and begin[key] and begin[key].isascii(), key)

    def state(point):
        fields = "free_bytes min_free_bytes largest_bytes arena_used_bytes stack_free_bytes"
        row = take("state", fields+" tasks", point=point, chip="ESP32", arena_bytes=40960,
                   **{k: c[k] for k in "cpu_hz tick_hz pm core priority".split()})
        for key in fields.split():
            integer(row[key], 1)
        require(65536 <= row["min_free_bytes"] <= row["free_bytes"] and
                row["largest_bytes"] <= row["free_bytes"] and row["stack_free_bytes"] >= 2048
                and row["arena_used_bytes"] <= row["arena_bytes"], "memory")
        tasks = row["tasks"]
        require(type(tasks) is list and tasks, "tasks")
        for t in tasks:
            require(type(t) is dict and set(t) == {"name", "state", "core", "priority"}, "task")
            for key in ("name", "state"):
                require(type(t[key]) is str and t[key], key)
            if t["core"] != "unbound":
                integer(t["core"], 0, 1)
            integer(t["priority"], 0, 24)
        for name, priority in (("worker", 2), ("manager", 1)):
            matches = [t for t in tasks if t["name"] == name]
            require(len(matches) == 1 and matches[0]["core"] == 1 and
                    matches[0]["priority"] == priority, name)
            allowed = ("blocked", "suspended") if name == "worker" else ("running",)
            require(matches[0]["state"] in allowed, name+" state")
        return row

    before = state("before")
    passed = {"pass": True}
    result = dict(input_id=c["input_id"], output=output, max_abs_error=0)
    take("reference", **passed, **result)
    clock = take("clock", "delta_hist zero_count min_positive_us", source=c["timer"],
                 nominal_us=1, reads=c["reads"], scale_check=True, **passed)
    hist = {}
    require(type(clock["delta_hist"]) is list, "histogram")
    last = -1
    for pair in clock["delta_hist"]:
        require(type(pair) is list and len(pair) == 2, "pair")
        last = integer(pair[0], last+1)
        hist[last] = integer(pair[1], 1)
    h = integer(clock["min_positive_us"], 1)
    require(sum(hist.values()) == c["reads"]-1 and integer(clock["zero_count"]) == hist.get(0, 0)
            and h == next((x for x in hist if x), None), "clock")
    seq = block = previous = idle = worker = longest = 0
    values, first, windows = {}, [], []
    for phase in ("empty", "warmup", "control"):
        values[phase] = []
        n = integer(c["expected"][phase], 1)
        size = integer(c["block_size"], 1, 4)
        require(n % size == 0, "partial block")
        for _ in range(n//size):
            block += 1
            start = previous
            for i in range(size):
                seq += 1
                row = take("sample", "start_us end_us elapsed_us", phase=phase, block=block,
                           seq=seq, status="ok", **passed,
                           **(result if phase != "empty" else dict.fromkeys(result)))
                a = integer(row["start_us"], previous)
                if i == 0:
                    start = a
                previous = integer(row["end_us"], a)
                y = integer(row["elapsed_us"], int(phase != "empty"))
                require(previous-a == y, f"elapsed {seq}")
                values[phase].append(y)
                if phase == "control" and i == 0:
                    first.append(y)
            w = take("window", "start_us end_us idle_before_us idle_after_us worker_before_us "
                     "worker_after_us residual_us", phase=phase, block=block, first_seq=seq-size+1,
                     last_seq=seq, core=c["core"], valid=True)
            a = integer(w["start_us"], windows[-1]["end_us"] if windows else 0, start)
            previous = integer(w["end_us"], previous)
            span = integer(previous-a, 1, 999999)
            longest = max(longest, span)
            ib = integer(w["idle_before_us"], idle, a)
            wb = integer(w["worker_before_us"], worker, a)
            idle = integer(w["idle_after_us"], ib, previous)
            worker = integer(w["worker_after_us"], wb+1, previous)
            residual = integer(w["residual_us"])
            require(residual == span-(idle-ib)-(worker-wb), f"residual {block}")
            windows.append(dict(w, fraction=residual/span))
    after = state("after")
    require(after["min_free_bytes"] <= before["min_free_bytes"] and
            after["stack_free_bytes"] <= before["stack_free_bytes"] and
            after["arena_used_bytes"] == before["arena_used_bytes"], "memory history")
    take("end", actual=c["expected"], failed=0, blocks=block, lines=len(rows), status="complete")
    require(index == len(rows), "extra records")
    m = quantile(values["control"], 50)
    e = quantile(values["empty"], 95)
    if d is None:
        d = m/10
    background = {}
    for phase in values:
        selected = [w for w in windows if w["phase"] == phase]
        residuals = [w["residual_us"] for w in selected]
        background[phase] = dict(min=min(residuals), median=quantile(residuals, 50),
                                 p95=quantile(residuals, 95), max=max(residuals),
                                 fraction=sum(residuals)/sum(w["end_us"]-w["start_us"]
                                                            for w in selected),
                                 span_us=selected[-1]["end_us"]-selected[0]["start_us"])
    return dict(M=m, p95=quantile(values["control"], 95), h=h, E=e, h_M=h/m, E_M=e/m,
                groups=groups(values["warmup"]), background=background,
                actual={k: len(v) for k, v in values.items()}, lines=index, blocks=block,
                control_min=min(values["control"]), control_max=max(values["control"]),
                empty50=quantile(values["empty"], 50), empty_max=max(values["empty"]),
                zeros=clock["zero_count"]/(c["reads"]-1), longest=longest,
                timer=budget(m, h, e, d), warmup=stable(values["warmup"], d),
                windows=windows, values=values, first=first, before=before, after=after)


def check_folder(folder):
    raw = (folder/"serial.log").read_bytes()
    registry = json.loads((folder/"registry.json").read_bytes(), object_pairs_hook=unique)
    require(digest(raw) == registry["sha256"], "checksum")
    c, p = (load(folder/name) for name in ("config.json", "experiment.json"))
    ref = (ROOT/"model/reference.json").read_bytes()
    require(digest(ref) == c["reference_id"], "reference")
    record = registry["prompt"]
    require(record["run"] == folder.name and record["exp"] == folder.parent.name, "path")
    prompt = "READY "+" ".join(f"{key}={record[key]}" for key in
                              ("exp", "run", "config_id", "protocol_id", "build_id"))
    text = raw.decode()
    prompts = [line for line in text.splitlines() if line.startswith("READY ")]
    require(prompts == [prompt] and prompt in text.split("TML1 ")[0], "prompt")
    expected = passports(folder/"sdkconfig", p["exp"].removeprefix("p20-"), c["block_size"])
    require(tuple(map(canonical, (c, p))) == tuple(map(canonical, expected)), "passports")
    require(registry["started"] is True, "cancelled")
    scout_exp = p["exp"].split("-")[0]+"-s"
    if p["exp"] != scout_exp:
        scouts = list((folder.parents[1]/scout_exp).glob("esp32-01-*"))
        require(len(scouts) == 1, "unique scout")
        scout = check_folder(scouts[0])
        require(scout["timer"] and scout["warmup"] and registry["d"] == scout["M"]/10,
                "scout budget")
    else:
        require("d" not in registry, "unexpected scout budget")
    report = validate(text, c, p, record, json.loads(ref)["expected"], registry.get("d"))
    return report


if __name__ == "__main__":
    report = check_folder(Path(sys.argv[1]))
    print(json.dumps({k: v for k, v in report.items() if k not in ("values", "windows", "first")}))
    require(report["timer"] and report["warmup"], "pilot criteria")
