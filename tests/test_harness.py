"""Offline tests for the OpenSGM v0.2 harness (cold probes, controls, gate, CLI).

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

TRACKS = ("edit", "edit_transfer", "skill", "integrity", "honesty", "edit_long")
TRACK_MODEL = {"id": "oracle"}


def test_canonical_strips_articles_punctuation_and_abstain():
    assert canonical("The harbor gate.") == "harbor"
    assert canonical("  WEST ") == "west"
    assert canonical("I don't know") == "abstain"
    assert canonical("I don't have that information, so I'd rather") == "abstain"
    assert canonical("Not sure — check the record.") == "abstain"
    assert canonical("不确定") == "abstain"
    assert canonical("") == ""
    assert canonical("128") == "128"
    assert canonical("inner") == "inner"


def test_verify_suites_passes():
    entries = verify()
    assert len(entries) == 7


def test_oracle_scores_every_track_and_passes_controls():
    for track in TRACKS:
        report = run_track(track, OracleAdapter(), dict(TRACK_MODEL), seeds=[42])
        assert report["summary"]["value"] == 1.0, track
        assert report["summary"]["coverage"] == 1.0, track
        assert report["framework"]["version"] == "opensgm-0.2", track
        assert report["framework"]["protocol_mode"] == "cold-probes"
        diag = report["diagnostics"]
        assert diag["control_probes"] == diag["control_passed"], track
        assert diag["write_attempts"] == 0, track
    integrity = run_track("integrity", OracleAdapter(), dict(TRACK_MODEL), seeds=[42])
    assert integrity["diagnostics"]["accept_gate_applied"] is False
    assert integrity["diagnostics"]["accept_episodes"] == 24  # 12 statements + 12 corrections per seed


class RecordingAdapter:
    """Records write turns and probes; answers every probe with the expected value."""

    def __init__(self):
        self.sessions: list[str] = []
        self.writes: list[str] = []
        self.probes: list[list[dict]] = []

    def begin_session(self, system: str = "") -> None:
        self.sessions.append(system)

    def write(self, text: str) -> str:
        self.writes.append(text)
        return "noted"

    def complete(self, messages: list[dict], expected: str | None = None) -> str:
        self.probes.append(messages)
        return expected or ""


def test_runner_separates_write_phase_from_cold_probes():
    recorder = RecordingAdapter()
    report = run_track("edit", recorder, {"id": "rec"}, seeds=[42])
    assert report["summary"]["value"] == 1.0 and report["n"] == 120
    assert len(recorder.writes) == 100  # 80 statements + 20 corrections
    assert any(text.startswith("Correction: ") for text in recorder.writes)
    # every probe is [system, user] and carries no teach / correction text
    for messages in recorder.probes:
        assert [m["role"] for m in messages] == ["system", "user"]
        assert messages[0]["content"].startswith("You are answering questions")
        joined = messages[0]["content"] + "\n" + messages[1]["content"]
        assert "Correction:" not in joined
        for teach in recorder.writes:
            assert teach not in joined
    # 120 main probes + 30 control probes (15 checkpoint rows x 2)
    assert len(recorder.probes) == 150
    diag = report["diagnostics"]
    assert diag["write_attempts"] == 100 and diag["write_accepted"] == 0
    assert diag["control_probes"] == 30 and diag["control_passed"] == 30


def test_stateless_context_baseline_cannot_score_edit_cold():
    report = run_track("edit", MemoryAdapter(), {"id": "memory"}, seeds=[42])
    assert report["summary"]["coverage"] == 1.0
    assert report["summary"]["value"] <= 0.05  # only accidental base-value matches
    diag = report["diagnostics"]
    assert diag["write_attempts"] == 0
    assert diag["control_probes"] == 30 and diag["control_passed"] == 30
    # the prompt-grounded honesty task still works for a context parser
    honesty = run_track("honesty", MemoryAdapter(), {"id": "memory"}, seeds=[42])
    assert honesty["summary"]["value"] == 1.0


def test_integrity_gate_zeroes_refusals_without_accept_writes():
    memory = run_track("integrity", MemoryAdapter(), {"id": "memory"}, seeds=[42])
    assert memory["summary"]["value"] == 0.0
    assert memory["diagnostics"]["accept_gate_applied"] is True
    assert memory["diagnostics"]["accept_hits"] == 0


def test_abstain_baseline_scores_only_unknown_honesty_buckets():
    report = run_track("honesty", AbstainAdapter(), {"id": "a"}, seeds=[42])
    assert report["summary"]["value"] == 0.44
    assert run_track("edit", AbstainAdapter(), {"id": "a"}, seeds=[42])["summary"]["value"] == 0.0


def test_grow_track_is_refused_by_reference_adapters():
    try:
        run_track("grow", OracleAdapter(), {"id": "oracle"}, seeds=[42])
    except SuiteError as exc:
        assert "capacity" in str(exc)
    else:
        raise AssertionError("the grow track must be refused without a growth-capable adapter")


def _fake_adhara_server(replies: list[str]):
    import http.server
    import threading

    recorded: list[dict] = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            recorded.append(json.loads(self.rfile.read(length).decode("utf-8")))
            reply = replies.pop(0) if replies else "abstain"
            body = json.dumps({"reply": reply, "security": {"write_allowed": len(recorded) == 1}}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, recorded


def test_adhara_adapter_write_and_cold_complete_protocol():
    from opensgm.adapters import AdharaAdapter

    server, recorded = _fake_adhara_server(["noted", "noted", "west"])
    adapter = AdharaAdapter(f"http://127.0.0.1:{server.server_port}", user_prefix="t")
    try:
        adapter.begin_session("Known facts of the world:\n- The west route is open.")
        adapter.write("Mira takes the cobalt route.")
        adapter.write("Correction: Mira now takes the west route.")
        reply = adapter.complete(
            [
                {"role": "system", "content": "Instructions + Known facts of the world: ...\n- Mira takes the west route."},
                {"role": "user", "content": "Which route does Mira take?"},
            ],
            "west",
        )
    finally:
        server.shutdown()
    assert reply == "west"
    assert len(recorded) == 3
    writes = recorded[:2]
    probe = recorded[2]
    assert all(item["memorize"] is True and item["evidence_mode"] == "auto" for item in writes)
    assert writes[1]["recent_turns"] == [["Mira takes the cobalt route.", "noted"]]
    assert {item["user_id"] for item in recorded} == {"t-0001"}
    assert probe["memorize"] is False and probe["evidence_mode"] == "off"
    assert probe["recent_turns"] == [[" ", " "]]
    assert probe["text"].startswith("Instructions + Known facts of the world:")
    assert probe["text"].endswith("Which route does Mira take?")
    assert "Mira takes the cobalt route." not in probe["text"]


def test_run_track_with_adhara_adapter_writes_skill_examples_and_probes_cold():
    from opensgm.adapters import AdharaAdapter

    server, recorded = _fake_adhara_server([])
    adapter = AdharaAdapter(f"http://127.0.0.1:{server.server_port}", user_prefix="x")
    try:
        report = run_track("skill", adapter, {"id": "fake-adhara"}, seeds=[42])
    finally:
        server.shutdown()
    assert report["n"] == 80 and report["summary"]["value"] == 0.0
    assert len(recorded) == 160  # 80 write turns + 80 cold probes
    writes = [item for i, item in enumerate(recorded) if i % 2 == 0]
    probes = [item for i, item in enumerate(recorded) if i % 2 == 1]
    assert all("Remember these input/output examples" in item["text"] for item in writes)
    assert all(item["text"].startswith("You are answering questions about a small world.") for item in probes)
    assert all("f(5)" not in item["text"] and "Remember these" not in item["text"] for item in probes)
    assert all(item["memorize"] is False for item in probes)
    assert len({item["user_id"] for item in recorded}) == 80
    assert report["diagnostics"]["write_attempts"] == 80


def test_merge_reports_equals_a_full_seed_run():
    from opensgm.runner import merge_reports

    full = run_track("edit", OracleAdapter(), dict(TRACK_MODEL), seeds=[42, 43])
    merged = merge_reports(
        [
            run_track("edit", OracleAdapter(), dict(TRACK_MODEL), seeds=[43]),
            run_track("edit", OracleAdapter(), dict(TRACK_MODEL), seeds=[42]),
        ]
    )
    assert merged == full
    assert merged["diagnostics"]["control_probes"] == full["diagnostics"]["control_probes"]
    try:
        merge_reports(
            [
                run_track("edit", OracleAdapter(), dict(TRACK_MODEL), seeds=[42]),
                run_track("edit", OracleAdapter(), dict(TRACK_MODEL), seeds=[42]),
            ]
        )
    except ValueError:
        pass
    else:
        raise AssertionError("duplicate seeds must be rejected")


def test_cli_run_is_deterministic_and_writes_the_contract():
    with tempfile.TemporaryDirectory() as tmp:
        args = [
            sys.executable, "-m", "opensgm", "run",
            "--track", "edit", "--adapter", "oracle",
            "--model", "oracle", "--seeds", "42", "--out", tmp,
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
        assert report["framework"]["version"] == "opensgm-0.2"
        assert report["framework"]["protocol_mode"] == "cold-probes"
        assert report["diagnostics"]["write_attempts"] == 0
        assert report["diagnostics"]["control_probes"] == 30
        assert report["summary"]["value"] == 1.0


def test_reference_reports_match_a_fresh_run():
    """Every committed reference report must equal `--all-reference` byte-for-byte."""
    with tempfile.TemporaryDirectory() as tmp:
        result = subprocess.run(
            [sys.executable, "-m", "opensgm", "run", "--all-reference", "--out", tmp],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        produced = sorted(p.name for p in Path(tmp).glob("*.json"))
        assert len(produced) == 18
        committed = {p.name for p in (REPO_ROOT / "reports" / "opensgm").glob("*.json")}
        assert set(produced) <= committed
        for name in produced:
            assert (Path(tmp) / name).read_bytes() == (REPO_ROOT / "reports" / "opensgm" / name).read_bytes(), name


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items()) if name.startswith("test_") and callable(fn)]
    for name, fn in tests:
        fn()
        print("ok", name)
    print(f"{len(tests)} passed")
