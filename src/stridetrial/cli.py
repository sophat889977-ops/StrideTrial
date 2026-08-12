"""Command-line interface for StrideTrial."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from . import __version__
from .analysis import analyze_manifest
from .demo import create_demo
from .io import load_manifest
from .report import write_report


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="stridetrial",
        description="Audit paired repeated experiments built from StrideLIO reports.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    inspect_parser = subparsers.add_parser("inspect", help="Check a manifest and list its design")
    inspect_parser.add_argument("manifest", type=Path)

    analyze_parser = subparsers.add_parser("analyze", help="Analyze a repeated-trial manifest")
    analyze_parser.add_argument("manifest", type=Path)
    analyze_parser.add_argument("--out", type=Path, required=True)
    analyze_parser.add_argument(
        "--fail-on-inconclusive",
        action="store_true",
        help="Return status 2 unless the verdict supports an improvement or regression",
    )

    demo_parser = subparsers.add_parser("demo", help="Create and analyze deterministic synthetic data")
    demo_parser.add_argument("--out", type=Path, required=True)
    return parser


def _inspect(path: Path) -> int:
    manifest, runs = load_manifest(path)
    experiment = manifest["experiment"]
    blocks = {run.block for run in runs if run.block}
    print(f"Experiment: {experiment.get('name', path.stem)}")
    print(f"Conditions: {experiment['baseline']} -> {experiment['candidate']}")
    print(f"Primary metric: {experiment['primary_metric']}")
    print(f"Runs: {len(runs)}; declared blocks: {len(blocks)}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "inspect":
            return _inspect(args.manifest)
        if args.command == "demo":
            manifest_path, json_path, html_path = create_demo(args.out)
            print(f"Manifest: {manifest_path}")
            print(f"JSON: {json_path}")
            print(f"HTML: {html_path}")
            return 0
        payload = analyze_manifest(args.manifest)
        json_path, html_path = write_report(payload, args.out)
        print(f"Verdict: {payload['verdict']['code']}")
        print(f"JSON: {json_path}")
        print(f"HTML: {html_path}")
        if args.fail_on_inconclusive and payload["verdict"]["code"] not in {
            "SUPPORTED_IMPROVEMENT",
            "SUPPORTED_REGRESSION",
        }:
            return 2
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"stridetrial: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
