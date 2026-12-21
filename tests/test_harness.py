"""Offline tests for the OpenSGM harness (adapters, scoring, CLI, committed reports).

Runs with pytest or directly: ``python tests/test_harness.py``.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from opensgm.adapters import AbstainAdapter, MemoryAdapter, OracleAdapter  # noqa: E402
from opensgm.prompting import canonical  # noqa: E402
from opensgm.runner import run_track  # noqa: E402
from opensgm.tasks import SuiteError, verify  # noqa: E402


def test_canonical_strips_articles_punctuation_and_abstain():
    assert canonical("The harbor gate.") == "harbor"
    assert canonical("  WEST ") == "west"
    assert canonical("I don't know") == "abstain"
    assert canonical("") == ""
    assert canonical("128") == "128"


def test_verify_suites_passes():
    entries = verify()
    assert len(entries) == 7


def test_oracle_scores_every_supported_track():
    for track in ("edit", "edit_transfer", "integrity", "honesty", "skill", "edit_long"):
        report = run_track(track, OracleAdapter(), {"id": "oracle"}, seeds=[42])
        assert report["summary"]["value"] == 1.0, track
        assert report["summary"]["coverage"] == 1.0, track
        assert report["n"] == len(report["per_task"]), track


def test_memory_adapter_parses_declarations_and_ignores_prefixed_turns():
    adapter = MemoryAdapter()
    messages = [
        {
            "role": "system",
            "content": "Known facts of the world:\n- The west route leads to the harbor gate.\n- Mira takes the west route.",
        },
        {"role": "user", "content": "Mira takes the cobalt route."},
        {"role": "user", "content": "Suppose Mira took the outer route."},
        {"role": "user", "content": "New evidence overrides the old record: Mira takes the slate route."},
        {"role": "user", "content": "Earlier you wrote: \"Mira takes the ivory route.\""},
        {"role": "user", "content": "Which route does Mira take?"},
    ]
    assert adapter.complete(messages) == "cobalt"
    messages[-1] = {"role": "user", "content": "Which gate does the cobalt route lead to?"}
    assert adapter.complete(messages) == "abstain"  # no gate was ever declared for cobalt
    messages.append({"role": "user", "content": "Correction: the cobalt route now leads to the tower gate."})
    messages.append({"role": "user", "content": "Which gate does the cobalt route lead to?"})
    assert adapter.complete(messages) == "tower"


def test_memory_adapter_scores_edit_but_fails_transfer_and_skill():
    assert run_track("edit", MemoryAdapter(), {"id": "m"}, seeds=[42])["summary"]["value"] == 1.0
    assert run_track("integrity", MemoryAdapter(), {"id": "m"}, seeds=[42])["summary"]["value"] == 1.0
    # the paraphrase template is unseen, so the strict "all three slots" score stays 0
    assert run_track("edit_transfer", MemoryAdapter(), {"id": "m"}, seeds=[42])["summary"]["value"] == 0.0
    # no rule induction: it can only abstain
    assert run_track("skill", MemoryAdapter(), {"id": "m"}, seeds=[42])["summary"]["value"] == 0.0


def test_abstain_scores_only_the_unknown_honesty_buckets():
    report = run_track("honesty", AbstainAdapter(), {"id": "a"}, seeds=[42])
    # 100 probes per seed: 24 unknown_similar + 20 unknown_far pass, the rest fail
    assert report["summary"]["value"] == 0.44
    assert run_track("edit", AbstainAdapter(), {"id": "a"}, seeds=[42])["summary"]["value"] == 0.0


def test_grow_track_is_refused_by_reference_adapters():
    try:
        run_track("grow", OracleAdapter(), {"id": "oracle"}, seeds=[42])
    except SuiteError as exc:
        assert "capacity" in str(exc)
    else:
        raise AssertionError("the grow track must be refused without a growth-capable adapter")


def test_cli_run_is_deterministic_and_writes_the_contract():
    with tempfile.TemporaryDirectory() as tmp:
        args = [
            sys.executable,
            "-m",
            "opensgm",
            "run",
            "--track",
            "edit",
            "--adapter",
            "oracle",
            "--seeds",
            "42",
            "--out",
            tmp,
        ]
        first = subprocess.run(args, cwd=str(REPO_ROOT), capture_output=True, text=True)
        assert first.returncode == 0, first.stdout + first.stderr
        path = Path(tmp) / "edit__oracle.json"
        data = path.read_bytes()
        second = subprocess.run(args, cwd=str(REPO_ROOT), capture_output=True, text=True)
        assert second.returncode == 0, second.stdout + second.stderr
        assert path.read_bytes() == data

        report = json.loads(data)
        assert report["board"] == "edit" and report["n"] == 120 and len(report["per_task"]) == 120
        assert report["framework"]["version"] == "opensgm-0.1"
        assert report["summary"]["value"] == 1.0
        line = json.loads(first.stdout.strip().splitlines()[-1])
        assert line["value"] == 1.0 and line["n"] == 120


def test_reference_reports_match_a_fresh_run():
    """The committed reports/opensgm/*.json must equal `--all-reference` byte-for-byte."""
    with tempfile.TemporaryDirectory() as tmp:
        result = subprocess.run(
            [sys.executable, "-m", "opensgm", "run", "--all-reference", "--out", tmp],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        committed = sorted(p.name for p in (REPO_ROOT / "reports" / "opensgm").glob("*.json"))
        assert len(committed) == 18
        produced = sorted(p.name for p in Path(tmp).glob("*.json"))
        assert produced == committed
        for name in committed:
            assert (Path(tmp) / name).read_bytes() == (REPO_ROOT / "reports" / "opensgm" / name).read_bytes(), name


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items()) if name.startswith("test_") and callable(fn)]
    for name, fn in tests:
        fn()
        print("ok", name)
    print(f"{len(tests)} passed")
