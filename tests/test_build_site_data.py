"""Offline tests for the OpenSGM site-data aggregator.

Runs with pytest or directly: ``python tests/test_build_site_data.py``.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BUILD = REPO_ROOT / "scripts" / "sgm" / "build_site_data.py"
PAYLOAD = REPO_ROOT / "scripts" / "sgm" / "payload.json"
GENERATED = REPO_ROOT / "src" / "data" / "opensgm.generated.json"
REPORTS = REPO_ROOT / "reports" / "opensgm"


def _load_builder():
    spec = importlib.util.spec_from_file_location("build_site_data", BUILD)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _payload() -> dict:
    boards = [{"id": "overall", "label": "Overall", "n": 100}]
    for board in ("edit", "edit_transfer", "grow", "skill", "integrity", "honesty"):
        boards.append({"id": board, "label": board, "n": 100})
    boards.append({"id": "edit_long", "label": "Long Edit Stream", "n": 100, "state": "pending"})
    return {
        "benchmark": {
            "name": "OpenSGM",
            "short": "SGM",
            "version": "0.1",
            "framework": "opensgm-0.2",
            "updated": "2026-01-01",
        },
        "composite": {"label": "Overall", "method": "equal weight"},
        "defaultBoard": "overall",
        "bootstrapSeed": 7,
        "boards": boards,
        "protocol": [],
        "datasets": [],
        "repro": {"command": "x", "repo": "x"},
    }


def _report(board: str, model: str, n: int = 100, covered: int = 100, hits: int = 64, version: str = "opensgm-0.2") -> dict:
    per_task = [
        {"episode_id": f"{board}-{i:04d}", "covered": i < covered, "scored": 1 if i < hits else 0}
        for i in range(n)
    ]
    return {
        "framework": {"version": version},
        "board": board,
        "n": n,
        "model": {
            "id": model,
            "label": model,
            "provider": "Independent",
            "mechanism": "test mechanism",
            "tier": "T1",
            "writes_weights": True,
        },
        "per_task": per_task,
    }


def test_tracks_fill_and_pending_is_kept():
    module = _load_builder()
    data = module.aggregate(_payload(), [_report("edit", "m1"), _report("honesty", "m1")])
    boards = {board["id"]: board for board in data["boards"]}
    assert boards["edit"]["rows"][0]["value"] == 0.64
    assert boards["edit"]["rows"][0]["coverage"] == 1.0
    assert "state" not in boards["edit"]
    assert boards["grow"]["state"] == "pending" and "rows" not in boards["grow"]
    assert boards["edit_long"]["state"] == "pending"
    assert boards["overall"]["state"] == "pending"  # two tracks is below the minimum of three


def test_overall_needs_three_tracks_and_is_equal_weight_mean():
    module = _load_builder()
    reports = [
        _report("edit", "m1", hits=80),
        _report("grow", "m1", hits=60),
        _report("skill", "m1", hits=40),
        _report("edit_transfer", "m1", hits=10),  # subset of edit; never double-counted
        _report("edit", "m2", hits=90),
        _report("grow", "m2", hits=90),  # m2 has only two tracks, so it stays out of overall
    ]
    data = module.aggregate(_payload(), reports)
    overall = {board["id"]: board for board in data["boards"]}["overall"]
    assert [row["id"] for row in overall["rows"]] == ["m1"]
    row = overall["rows"][0]
    assert row["value"] == 0.6
    assert row["n"] == 300
    assert row["ci"][0] < row["value"] < row["ci"][1]


def test_stale_framework_reports_are_ignored():
    module = _load_builder()
    data = module.aggregate(_payload(), [_report("edit", "m1", version="opensgm-0.0")])
    boards = {board["id"]: board for board in data["boards"]}
    assert boards["edit"]["state"] == "pending"
    assert data["_generated"]["reports"] == 0


def test_accuracy_is_over_covered_episodes_not_all():
    module = _load_builder()
    data = module.aggregate(_payload(), [_report("edit", "m1", n=100, covered=50, hits=25)])
    row = {board["id"]: board for board in data["boards"]}["edit"]["rows"][0]
    assert row["value"] == 0.5  # 25 / 50 covered, not 25 / 100
    assert row["coverage"] == 0.5


def test_empty_reports_keep_every_board_pending():
    module = _load_builder()
    data = module.aggregate(_payload(), [])
    for board in data["boards"]:
        assert board["state"] == "pending"
        assert "rows" not in board
    assert data["_generated"]["reports"] == 0
    assert set(data["_generated"]) == {"tool", "reports"}


def test_shipped_payload_matches_committed_reports():
    """The committed payload must equal a fresh aggregation over reports/opensgm."""
    module = _load_builder()
    payload = json.loads(PAYLOAD.read_text(encoding="utf-8"))
    reports = module.load_reports(REPORTS)
    assert len(reports) >= 18  # 18 reference baselines + measured models
    assert module.render(payload, reports) == GENERATED.read_text(encoding="utf-8")
    data = json.loads(GENERATED.read_text(encoding="utf-8"))
    assert data["_generated"]["reports"] == len(reports)
    boards = {board["id"]: board for board in data["boards"]}
    assert boards["grow"]["state"] == "pending" and "rows" not in boards["grow"]
    for board_id in ("overall", "edit", "edit_transfer", "skill", "integrity", "honesty", "edit_long"):
        row_ids = {row["id"] for row in boards[board_id]["rows"]}
        assert {"oracle", "regex-memory", "always-abstain"} <= row_ids, board_id
    assert set(data) == {
        "benchmark",
        "composite",
        "defaultBoard",
        "bootstrapSeed",
        "boards",
        "protocol",
        "datasets",
        "repro",
        "_generated",
    }
    assert set(data) == {
        "benchmark",
        "composite",
        "defaultBoard",
        "bootstrapSeed",
        "boards",
        "protocol",
        "datasets",
        "repro",
        "_generated",
    }


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items()) if name.startswith("test_") and callable(fn)]
    for name, fn in tests:
        fn()
        print("ok", name)
    print(f"{len(tests)} passed")
