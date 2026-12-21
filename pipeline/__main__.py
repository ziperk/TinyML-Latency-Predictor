"""Command-line entry point for offline experiment data preparation."""

import argparse
import sys
from datetime import timedelta
from pathlib import Path

from pipeline.dataset.storage import publish, save_failure, write_json
from pipeline.errors import PipelineError
from pipeline.ingest.registry import ROOT, load_registry


def check_registry(registry: Path, out: Path) -> None:
    rows = []
    for attempt in load_registry(registry):
        rows.append({
            **attempt.entry,
            "started": attempt.started.isoformat(),
            "finished": attempt.finished.isoformat(),
            "elapsed_us": (attempt.finished - attempt.started) // timedelta(microseconds=1),
            "collector_status": attempt.manifest["status"],
            "decision": attempt.decision,
            "reason": attempt.reason,
        })
    with publish(out) as staging:
        write_json(staging / "attempts.json", rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m pipeline",
        description="Offline preparation of ESP32 inference measurements.",
    )
    commands = parser.add_subparsers(dest="command")
    check = commands.add_parser("check-registry", help="Verify sources without grading samples")
    check.add_argument("--registry", type=Path, required=True)
    check.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 0
    if not args.out.name or args.out.resolve().is_relative_to((ROOT / "data/raw").resolve()):
        parser.error("Choose a new output directory outside data/raw")
    try:
        check_registry(args.registry, args.out)
    except PipelineError as error:
        print(error, file=sys.stderr)
        try:
            print(save_failure(args.out, error), file=sys.stderr)
        except OSError:
            print("Cannot save failure report", file=sys.stderr)
            return 5
        return error.code
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
