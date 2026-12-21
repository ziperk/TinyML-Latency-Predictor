"""Generate and independently verify the fixed int8 Micro Speech fixture."""

import argparse
import hashlib
import json
from importlib.metadata import version
from pathlib import Path

import numpy as np
from ai_edge_litert.interpreter import Interpreter, OpResolverType

ROOT = Path(__file__).resolve().parents[1] / "model"
MODEL = ROOT / "micro_speech_quantized.tflite"
MODEL_ID = "09e5e2a9dfb2d8ed78802bf18ce297bff54281a66ca18e0c23d69ca14f822a83"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify_bytes(data, expected):
    if digest(data) != expected:
        raise ValueError("Artifact SHA-256 mismatch")


def input_bytes(offset=0):
    return bytes((37 * i + offset + 128) % 256 for i in range(1960))


def interpreter():
    model = MODEL.read_bytes()
    verify_bytes(model, MODEL_ID)
    engine = Interpreter(model_content=model, num_threads=1,
                         experimental_op_resolver_type=OpResolverType.BUILTIN_REF)
    engine.allocate_tensors()
    return engine


def describe(detail):
    scale, zero = detail["quantization"]
    return dict(shape=detail["shape"].tolist(), dtype=detail["dtype"].__name__,
                scale=scale, zero_point=zero)


def validate_input(info):
    if info != dict(shape=[1, 1960], dtype="int8", scale=0.10171568393707275,
                    zero_point=-128):
        raise ValueError("Unexpected input metadata")


def matches(expected, actual, tolerance=0):
    if len(expected) != 4 or len(actual) != 4:
        return False
    return all(type(x) is int and type(y) is int and -128 <= x <= 127
               and -128 <= y <= 127 and abs(x - y) <= tolerance
               for x, y in zip(expected, actual))


def calculate():
    engine = interpreter()
    source, = engine.get_input_details()
    dest, = engine.get_output_details()
    validate_input(describe(source))
    if describe(dest) != dict(shape=[1, 4], dtype="int8", scale=1/256, zero_point=-128):
        raise ValueError("Unexpected output metadata")

    def run(offset):
        data = np.frombuffer(input_bytes(offset), dtype=np.int8).reshape(1, 1960)
        engine.set_tensor(source["index"], data)
        engine.invoke()
        return engine.get_tensor(dest["index"])[0].tolist()

    y, other = run(0), run(1)
    if matches(y, other) or max(y) == 127 or len(set(y)) == 1:
        raise ValueError("Degenerate output or failed input sensitivity check")
    return dict(model_id=MODEL_ID, input_id=digest(input_bytes()),
                runtime="ai-edge-litert", version=version("ai-edge-litert"),
                resolver="BUILTIN_REF", threads=1, input=describe(source),
                output=describe(dest), expected=y, tolerance=0, offset_one=other)


def check_saved(generate=False):
    info = calculate()
    encoded = (json.dumps(info, indent=2, sort_keys=True) + "\n").encode()
    data, reference = ROOT / "input.bin", ROOT / "reference.json"
    if generate:
        if data.exists() or reference.exists():
            raise FileExistsError("Refusing to overwrite existing fixtures")
        data.write_bytes(input_bytes())
        reference.write_bytes(encoded)
    verify_bytes(data.read_bytes(), info["input_id"])
    verify_bytes(reference.read_bytes(), digest(encoded))
    return digest(encoded)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--generate", action="store_true")
    print("reference_id =", check_saved(parser.parse_args().generate))
