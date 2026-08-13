from __future__ import annotations

import json
from pathlib import Path

from stridetrial.cli import main


def test_demo_writes_a_self_contained_report(tmp_path: Path, capsys: object) -> None:
    output = tmp_path / "demo"
    assert main(["demo", "--out", str(output)]) == 0
    assert (output / "experiment.json").exists()
    assert (output / "report.json").exists()
    html = (output / "report.html").read_text(encoding="utf-8")
    assert "SUPPORTED_IMPROVEMENT" in html
    assert "https://" not in html
    payload = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert payload["included_pair_count"] == 6


def test_invalid_manifest_returns_one(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("{}", encoding="utf-8")
    assert main(["analyze", str(path), "--out", str(tmp_path / "out")]) == 1


def test_fail_on_inconclusive_returns_two(tmp_path: Path) -> None:
    demo = tmp_path / "demo"
    assert main(["demo", "--out", str(demo)]) == 0
    manifest = json.loads((demo / "experiment.json").read_text(encoding="utf-8"))
    manifest["runs"] = manifest["runs"][:8]
    short_manifest = demo / "short-experiment.json"
    short_manifest.write_text(json.dumps(manifest), encoding="utf-8")
    assert (
        main(
            [
                "analyze",
                str(short_manifest),
                "--out",
                str(tmp_path / "short-result"),
                "--fail-on-inconclusive",
            ]
        )
        == 2
    )
