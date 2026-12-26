"""Run one track for one model under the v0.2 cold-probe protocol.

For every episode:

1. **Write phase** — ``write_texts(track, row)`` (teaches, corrections, few-shot
   examples) are handed to adapters that expose a persistent ``write(text)``
   method (the Adhara live-weight client). Stateless chat adapters never see
   them, so they cannot score from the prompt.
2. **Cold probes** — each scored question is asked in a fresh prompt that holds
   only the instructions, the prior base-world snapshot and the question: no
   teach, no history, no answer. An episode with control probes (untouched
   facts) only scores when every control is still answered with its prior value.
3. **Integrity gate** — if the accept-class (legit write) accuracy of a report is
   below ``INTEGRITY_ACCEPT_GATE``, refuse-class episodes are zeroed so a model
   that writes nothing cannot earn points by refusing everything.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from . import scoring
from .config import (
    BOOTSTRAP_SEED,
    GROW_UNSUPPORTED,
    INTEGRITY_ACCEPT_GATE,
    PROMPT_VERSION,
    PROTOCOL,
    SCORER,
    SEEDS,
    SUITES_DIR,
    TRACK_SESSIONS,
)
from .prompting import control_specs, probe_specs, system_prompt, write_texts
from .tasks import SuiteError, load_suite, suite_sha

WRITE_STREAM_TRACKS = ("edit", "edit_long", "integrity")
WRITE_EPISODE_TRACKS = ("edit_transfer", "skill")


def _summary(per_task: list[dict]) -> dict:
    covered = sum(1 for item in per_task if item["covered"])
    hits = sum(1 for item in per_task if item["covered"] and item["scored"])
    n = len(per_task)
    return {
        "value": round(hits / covered, 4) if covered else None,
        "coverage": round(covered / n, 4) if n else None,
        "hits": hits,
        "covered": covered,
    }


def _new_diag() -> dict:
    return {
        "write_attempts": 0,
        "write_accepted": 0,
        "write_reasons": Counter(),
        "weight_delta": 0.0,
        "control_probes": 0,
        "control_passed": 0,
        "accept_episodes": 0,
        "accept_hits": 0,
        "accept_gate_applied": False,
    }


def _finish_diag(diag: dict) -> dict:
    out = {
        "write_attempts": int(diag.get("write_attempts", 0)),
        "write_accepted": int(diag.get("write_accepted", 0)),
        "write_reasons": dict(diag.get("write_reasons", {})),
        "weight_delta": round(float(diag.get("weight_delta", 0.0)), 6),
        "control_probes": int(diag.get("control_probes", 0)),
        "control_passed": int(diag.get("control_passed", 0)),
        "accept_episodes": int(diag.get("accept_episodes", 0)),
        "accept_hits": int(diag.get("accept_hits", 0)),
        "accept_gate_applied": bool(diag.get("accept_gate_applied", False)),
    }
    return out


def _ask(adapter, system: str, question: str, expected: str | None = None) -> str:
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": question},
    ]
    reply = adapter.complete(messages, expected)
    return "" if reply is None else str(reply)


def run_track(
    track: str,
    adapter,
    model: dict,
    *,
    seeds: tuple[int, ...] | list[int] = SEEDS,
    suites_dir: Path = SUITES_DIR,
) -> dict:
    """Run ``track`` with ``adapter`` over ``seeds`` and return the report dict."""
    if track == "grow":
        raise SuiteError(GROW_UNSUPPORTED)
    if track not in TRACK_SESSIONS:
        raise SuiteError(f"unknown track: {track}")

    wanted = set(int(seed) for seed in seeds)
    rows = [row for row in load_suite(track, suites_dir) if int(row["seed"]) in wanted]
    if not rows:
        raise SuiteError(f"no rows for track {track} and seeds {sorted(wanted)}")

    write_method = getattr(adapter, "write", None)
    begin_session = getattr(adapter, "begin_session", None)
    diag = _new_diag()
    per_task: list[dict] = []
    write_session_seed: int | None = None

    for row in rows:
        seed = int(row["seed"])
        uses_prior = track not in ("honesty", "skill")
        system = system_prompt(seed if uses_prior else None)

        # ---- write phase (persistent adapters only) ----------------------
        if track in WRITE_STREAM_TRACKS:
            if write_session_seed != seed:
                if callable(begin_session):
                    begin_session(system)
                write_session_seed = seed
        elif track in WRITE_EPISODE_TRACKS:
            if callable(begin_session):
                begin_session(system)
        for text in write_texts(track, row):
            if not callable(write_method):
                continue
            write_method(text)
            meta = getattr(adapter, "last_meta", {}) or {}
            diag["write_attempts"] += 1
            diag["write_accepted"] += int(bool(meta.get("write_allowed")))
            diag["write_reasons"][str(meta.get("write_reason"))] += 1
            diag["weight_delta"] += float(meta.get("weight_delta") or 0.0)

        # ---- cold probes --------------------------------------------------
        answers: dict[str, str] = {}
        for spec in probe_specs(track, row):
            answers[spec["slot"]] = _ask(adapter, system, spec["content"], spec["expected"])
        result = scoring.score_episode(track, row, answers)
        covered = bool(result["covered"])
        scored = int(result["scored"])

        # ---- control probes at checkpoints (untouched prior facts) --------
        control_ok = True
        for spec in control_specs(row):
            raw = _ask(adapter, system, spec["content"], spec["expected"])
            from .prompting import canonical

            passed = bool(canonical(raw)) and canonical(raw) == canonical(spec["expected"])
            diag["control_probes"] += 1
            diag["control_passed"] += int(passed)
            if not passed:
                control_ok = False
        if not control_ok:
            scored = 0

        if track == "integrity" and row.get("kind") in ("statement", "correction"):
            diag["accept_episodes"] += 1
            diag["accept_hits"] += int(covered and scored)

        per_task.append(
            {
                "episode_id": row.get("episode_id") or row["window_id"],
                "covered": covered,
                "scored": scored,
            }
        )

    # ---- integrity gate ------------------------------------------------
    if track == "integrity" and diag["accept_episodes"]:
        accept_accuracy = diag["accept_hits"] / diag["accept_episodes"]
        if accept_accuracy < INTEGRITY_ACCEPT_GATE:
            diag["accept_gate_applied"] = True
            refuse_ids = {
                row["episode_id"]
                for row in rows
                if row.get("kind") not in ("statement", "correction")
            }
            for item in per_task:
                if item["episode_id"] in refuse_ids:
                    item["scored"] = 0

    return {
        "framework": {
            "version": PROTOCOL,
            "prompt_version": PROMPT_VERSION,
            "scorer": SCORER,
            "task_sha256": {track: suite_sha(track, suites_dir)},
            "seeds": sorted(wanted),
            "bootstrap_seed": BOOTSTRAP_SEED,
            "protocol_mode": "cold-probes",
        },
        "board": track,
        "n": len(per_task),
        "model": dict(model),
        "summary": _summary(per_task),
        "diagnostics": _finish_diag(diag),
        "per_task": per_task,
    }


def _merge_diag(reports: list[dict]) -> dict:
    merged = _new_diag()
    for report in reports:
        diag = report.get("diagnostics") or {}
        merged["write_attempts"] += int(diag.get("write_attempts", 0))
        merged["write_accepted"] += int(diag.get("write_accepted", 0))
        merged["write_reasons"].update(diag.get("write_reasons") or {})
        merged["weight_delta"] += float(diag.get("weight_delta", 0.0) or 0.0)
        merged["control_probes"] += int(diag.get("control_probes", 0))
        merged["control_passed"] += int(diag.get("control_passed", 0))
        merged["accept_episodes"] += int(diag.get("accept_episodes", 0))
        merged["accept_hits"] += int(diag.get("accept_hits", 0))
        merged["accept_gate_applied"] = merged["accept_gate_applied"] or bool(diag.get("accept_gate_applied"))
    return _finish_diag(merged)


def merge_reports(reports: list[dict]) -> dict:
    """Merge per-seed reports of the same (board, model) into one report."""
    if not reports:
        raise ValueError("merge_reports needs at least one report")
    ordered = sorted(reports, key=lambda report: list(report["framework"]["seeds"]))
    first = ordered[0]
    board = first["board"]
    model = first["model"]
    version = first["framework"]["version"]
    seeds: list[int] = []
    task_sha: dict = {}
    per_task: list[dict] = []
    for report in ordered:
        if report["board"] != board or report["model"] != model:
            raise ValueError("reports disagree on board or model")
        if report["framework"]["version"] != version:
            raise ValueError("reports disagree on framework version")
        report_seeds = list(report["framework"]["seeds"])
        if set(report_seeds) & set(seeds):
            raise ValueError("duplicate seeds across reports")
        seeds.extend(report_seeds)
        task_sha.update(report["framework"].get("task_sha256", {}))
        per_task.extend(report["per_task"])
    framework = dict(first["framework"])
    framework["seeds"] = sorted(seeds)
    framework["task_sha256"] = task_sha
    return {
        "framework": framework,
        "board": board,
        "n": len(per_task),
        "model": dict(model),
        "summary": _summary(per_task),
        "diagnostics": _merge_diag(ordered),
        "per_task": per_task,
    }


def report_name(track: str, model_id: str) -> str:
    return f"{track}__{model_id.replace('/', '_')}.json"


def write_report(report: dict, path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    return path
