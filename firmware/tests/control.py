"""Check the frozen control passports and bind a build before the first start."""
import json
import sys
from pathlib import Path
from config_id import ROOT, canonical, digest, load, passports

EXP = "c20-v1"
RAW = ROOT.parent/"data/raw"/EXP
CID = "18991229728af6803b00c44ae66226f11ce5044dfebcf5198493cc38f6379e82"
PID = "b3fb12942eee9488d3a2871fc701eb663231e0d495bc4c701ce2a4fdcc90c338"
EXPERIMENT = dict(exp=EXP, mode="control", protocol_id=PID)


def checked(folder, sdk):
    c = load(folder/"config.json")
    p = load(folder/"experiment.json")
    if digest((ROOT/"docs/control.md").read_bytes()) != PID or p != EXPERIMENT:
        raise ValueError("protocol mismatch")
    if digest(canonical(c)) != CID or c != passports(sdk, "q20-a", 2)[0]:
        raise ValueError("control configuration mismatch")
    return c


def bind(build, c):
    elf = digest((build/"tinyml_control.elf").read_bytes())
    image = (build/"tinyml_control.bin").read_bytes()
    if image[176:208].hex() != elf or any(image.count(canonical(o)) != 1 for o in (c, EXPERIMENT)):
        raise ValueError("embedded passport or ELF mismatch")
    record = dict(EXPERIMENT, config_id=CID, build_id=elf, image_id=digest(image))
    RAW.mkdir(exist_ok=True, parents=True)
    with (RAW/"build.json").open("xb") as file:
        file.write(canonical(record))
    print(record)


if __name__ == "__main__":
    sdk = Path(sys.argv[1])
    c = checked(ROOT/"config/control", sdk)
    if sys.argv[2] == "--bind":
        bind(sdk.parent, c)
    else:
        fields = [EXP, PID, CID, c["board_id"], c["model_id"], c["input_id"],
                  c["reference_id"], c["observation"]]
        counts = ",".join(str(c["expected"][k]) for k in ("empty", "warmup", "control"))
        settings = ",".join(str(c[k]) for k in ("block_size", "pause_ticks", "reads"))
        body = ",".join(map(json.dumps, fields)) + ",{" + counts + "}," + settings
        Path(sys.argv[2]).write_text("constexpr Config cfg = {" + body + "};\n", encoding="ascii")
