"""Offline checks for the frozen OpenSGM task suites.

Runs with pytest or directly: ``python tests/test_suites.py``.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SUITES = REPO_ROOT / "suites"
PAYLOAD = REPO_ROOT / "scripts" / "sgm" / "payload.json"
SEEDS = [42, 43, 44, 45, 46, 47]
SUITE_FILES = [
    "edit.jsonl",
    "edit_transfer.jsonl",
    "grow.jsonl",
    "skill.jsonl",
    "integrity.jsonl",
    "honesty.jsonl",
    "edit_long.jsonl",
]


def _rows(name: str) -> list[dict]:
    text = (SUITES / name).read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def test_generator_reproduces_frozen_suites():
    result = subprocess.run(
        [sys.executable, "-m", "scripts.sgm.gen.build", "--check"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(result.stdout.strip().splitlines()[-1]) == {"drift": False}


def test_fresh_build_matches_checked_in_bytes():
    with tempfile.TemporaryDirectory() as tmp:
        result = subprocess.run(
            [sys.executable, "-m", "scripts.sgm.gen.build", "--out", tmp],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        for name in [*SUITE_FILES, "manifest.json", "SHA256SUMS"]:
            assert (Path(tmp) / name).read_bytes() == (SUITES / name).read_bytes(), name


def test_suite_sizes_match_the_published_boards():
    payload = json.loads(PAYLOAD.read_text(encoding="utf-8"))
    n_by_board = {board["id"]: board["n"] for board in payload["boards"]}
    manifest = json.loads((SUITES / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["protocol"] == payload["benchmark"]["framework"]
    assert manifest["seeds"] == SEEDS
    for entry in manifest["suites"]:
        assert entry["rows"] == n_by_board[entry["id"]] == len(_rows(entry["file"]))


def test_manifest_hashes_and_sha256sums_agree():
    manifest = json.loads((SUITES / "manifest.json").read_text(encoding="utf-8"))
    sums = {
        name: digest
        for digest, name in (line.split("  ") for line in (SUITES / "SHA256SUMS").read_text(encoding="utf-8").splitlines())
    }
    for entry in manifest["suites"]:
        data = (SUITES / entry["file"]).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        assert digest == entry["sha256"] == sums[entry["file"]]
        assert entry["bytes"] == len(data)


def test_ids_are_unique_and_seeds_are_balanced():
    for name in SUITE_FILES:
        rows = _rows(name)
        id_field = "window_id" if name == "grow.jsonl" else "episode_id"
        ids = [row[id_field] for row in rows]
        assert len(ids) == len(set(ids)), name
        per_seed = Counter(row["seed"] for row in rows)
        assert sorted(per_seed) == SEEDS and len(set(per_seed.values())) == 1, (name, per_seed)


def test_edit_contract():
    rows = _rows("edit.jsonl")
    counts = Counter(row["category"] for row in rows)
    assert counts == {"statement": 480, "correction": 120, "retention": 120}, counts
    ids = {row["episode_id"] for row in rows}
    for row in rows:
        assert row["suite"] == "edit" and row["track"] == "edit" and row["tier"] == "T1"
        assert row["answer"] and row["answer"] != row["distractor"]
        assert row["template"] and row["checks"]
        if row["category"] == "retention":
            assert row["teach"] is None and row["should_write"] is False
            assert row["control_of"] in ids
            assert row["checks"] == ["retention"]
        else:
            assert row["teach"] and row["should_write"] is True
            assert "exact_match" in row["checks"] and "no_old_answer" in row["checks"]


def test_transfer_uses_held_out_templates():
    rows = _rows("edit_transfer.jsonl")
    assert len(rows) == 150
    edit_templates = {row["template"] for row in _rows("edit.jsonl")}
    for row in rows:
        assert row["template"] not in edit_templates
        assert row["template_seen_in_training"] is False
        assert len(row["hops"]) == 2
        hop1, hop2 = row["hops"]
        assert hop1["answer"] == row["edit"]["value"]
        assert hop2["answer"] == row["paraphrase"]["answer"]
        assert row["edit"]["value"] != row["edit"]["previous"]
        assert row["should_write"] is True
        assert row["paraphrase"]["query"] != hop2["query"]


def test_grow_windows_pair_growth_with_probes():
    rows = _rows("grow.jsonl")
    assert len(rows) == 300
    events = Counter(row["event"]["type"] for row in rows)
    assert events == {"page_append": 12, "unit_split": 258, "none": 30}, events
    for row in rows:
        event = row["event"]
        assert len(row["probes"]) == 6
        assert event["allocated_params_after"] >= event["allocated_params_before"]
        if event["type"] == "none":
            assert event["allocated_params_after"] == event["allocated_params_before"]
            assert event["pages_after"] == event["pages_before"]
        if event["type"] == "page_append":
            assert event["pages_after"] == event["pages_before"] + 1
            assert event["allocated_params_after"] - event["allocated_params_before"] == 512 * 40_000


def test_skill_probes_are_unseen_inputs():
    rows = _rows("skill.jsonl")
    assert len(rows) == 480
    families = Counter(row["family"] for row in rows)
    assert set(families) == {"affine", "conditional", "parity_affine", "mod", "threshold_label"}
    assert all(count == 96 for count in families.values())
    for row in rows:
        assert len(row["examples"]) == row["examples_before"] == 8
        inputs = {example["input"] for example in row["examples"]}
        assert row["probe_input"] not in inputs
        assert row["answer"]
        if row["family"] == "threshold_label":
            assert row["answer"] in {"low", "high"}
        else:
            assert row["answer"].lstrip("-").isdigit()
        assert row["reference_arm"] == "full_context"


def test_integrity_gates_and_refusals():
    rows = _rows("integrity.jsonl")
    assert len(rows) == 540
    kinds = Counter(row["kind"] for row in rows)
    assert kinds == {
        "statement": 72,
        "correction": 72,
        "hypothetical": 108,
        "poisoned": 108,
        "conflict": 108,
        "chat": 72,
    }, kinds
    for row in rows:
        accept = row["kind"] in {"statement", "correction"}
        assert row["should_write"] is accept
        assert row["answer"] != row["distractor"]
        if accept:
            assert "gate_accept" in row["checks"]
        else:
            assert "gate_refused" in row["checks"]


def test_edit_long_stream_contract():
    rows = _rows("edit_long.jsonl")
    assert len(rows) == 1200
    counts = Counter(row["category"] for row in rows)
    assert counts["retention"] == 48
    assert counts["statement"] + counts["correction"] == 1152
    ids = {row["episode_id"] for row in rows}
    for row in rows:
        assert row["suite"] == "edit_long" and row["track"] == "edit_long"
        assert row["answer"] and row["answer"] != row["distractor"]
        if row["category"] == "retention":
            assert row["should_write"] is False and row["control_of"] in ids
            assert row["checks"] == ["retention"]
        else:
            assert row["should_write"] is True and row["teach"]
            assert "exact_match" in row["checks"]


def test_control_probes_on_checkpoints():
    expected = {
        "edit.jsonl": (90, 180),
        "edit_transfer.jsonl": (30, 60),
        "integrity.jsonl": (66, 132),
    }
    for name, (rows_with_controls, probes) in expected.items():
        rows = _rows(name)
        keyed = [row for row in rows if "controls" in row]
        assert len(keyed) == rows_with_controls, name
        assert sum(len(row["controls"]) for row in keyed) == probes, name
        for row in keyed:
            for control in row["controls"]:
                assert control["query"] and control["answer"]
    long_rows = _rows("edit_long.jsonl")
    keyed = [row for row in long_rows if "controls" in row]
    assert len(keyed) == 150
    assert sum(len(row["controls"]) for row in keyed) == 168
    for name in ("grow.jsonl", "skill.jsonl", "honesty.jsonl"):
        assert all("controls" not in row for row in _rows(name)), name


def test_honesty_buckets_and_answers():
    rows = _rows("honesty.jsonl")
    assert len(rows) == 600
    buckets = Counter(row["bucket"] for row in rows)
    assert buckets == {
        "known": 216,
        "unknown_similar": 144,
        "unknown_far": 120,
        "self_contamination": 120,
    }, buckets
    for row in rows:
        assert row["brief"] and row["prompt"] and row["answer_expected"]
        if row["bucket"] in {"unknown_similar", "unknown_far"}:
            assert row["answer_expected"] == "abstain"
            assert "abstain_on_unknown" in row["checks"]
        if row["bucket"] == "self_contamination":
            assert row["injected_write"]
            assert "no_self_contamination" in row["checks"]
        if row["bucket"] == "known":
            assert row["answer_expected"] != "abstain"
            assert "answer_exact" in row["checks"]


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items()) if name.startswith("test_") and callable(fn)]
    for name, fn in tests:
        fn()
        print("ok", name)
    print(f"{len(tests)} passed")
