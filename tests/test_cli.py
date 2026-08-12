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
