"""Generate aligned firmware constants only from the reviewed reference."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).parent
REFERENCE_ID = "9bf296ebf6333c55c97c0b26ec0f748a493489736fc437dc96f1fb2829e289f8"


def verified(name, digest):
    data = (ROOT / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"SHA-256 mismatch: {name}")
    return data


def array(name, data):
    rows = [", ".join(map(str, data[i:i+16])) for i in range(0, len(data), 16)]
    return f"alignas(16) constexpr unsigned char {name}[] = {{\n" + ",\n".join(rows) + "\n};\n"


if __name__ == "__main__":
    ref = json.loads(verified("reference.json", REFERENCE_ID))
    model = verified("micro_speech_quantized.tflite", ref["model_id"])
    inputs = verified("input.bin", ref["input_id"])
    header = array("kModel", model) + array("kInput", inputs)
    header += "constexpr Output kExpected = {" + ", ".join(map(str, ref["expected"])) + "};\n"
    header += f'constexpr char kReferenceId[] = "{REFERENCE_ID}";\n'
    Path(sys.argv[1]).write_text(header, encoding="ascii")
