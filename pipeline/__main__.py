"""Command-line entry point for offline experiment data preparation."""

import argparse
import sys
from datetime import timedelta
from pathlib import Path

from pipeline.dataset.audit import audit
from pipeline.dataset.release import build, verify, version_name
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
    for name, description in (
        ("check-registry", "Verify sources without grading samples"),
        ("audit", "Audit source quality and exclusions by role"),
        ("build", "Publish a frozen TML3 pilot dataset"),
    ):
        command = commands.add_parser(name, help=description)
        command.add_argument("--registry", type=Path, required=True)
        command.add_argument("--out", type=Path, required=True)
        if name == "build":
            command.add_argument("--version", required=True)
            command.add_argument("--parent", help="Previous version in the same output directory")
    replay = commands.add_parser("verify", help="Rebuild and compare every file")
    replay.add_argument("--dataset", type=Path, required=True)
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 0
    target = args.dataset if args.command == "verify" else args.out
    if args.command == "build":
        try:
            target = args.out / version_name(args.version)
        except PipelineError as error:
            parser.error(error.reason)
    if (not target.name or target.name == ".."
            or target.resolve().is_relative_to((ROOT / "data/raw").resolve())):
        parser.error("Choose a new output directory outside data/raw")
    try:
        if args.command == "verify":
            verify(target)
        elif args.command == "build":
            build(args.registry, target, args.parent)
        elif args.command == "audit":
            audit(args.registry, target)
        else:
            check_registry(args.registry, target)
    except PipelineError as error:
        print(error, file=sys.stderr)
        try:
            print(save_failure(target, error), file=sys.stderr)
        except OSError:
            print("Cannot save failure report", file=sys.stderr)
            return 5
        return error.code
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
