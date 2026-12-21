"""Run one track for one model and build a report JSON in the published contract."""

from __future__ import annotations

import json
from pathlib import Path

from . import scoring
from .config import (
    BOOTSTRAP_SEED,
    GROW_UNSUPPORTED,
    PROMPT_VERSION,
    PROTOCOL,
    SCORER,
    SEEDS,
    SUITES_DIR,
    TRACK_SESSIONS,
)
from .prompting import episode_turns, system_prompt
from .tasks import SuiteError, load_suite, suite_sha


class Session:
    """A chat transcript: context turns plus question turns that record the reply."""

    def __init__(self, adapter, system: str) -> None:
        self.adapter = adapter
        self.messages: list[dict] = [{"role": "system", "content": system}]

    def context(self, text: str) -> None:
        self.messages.append({"role": "user", "content": text})

    def ask(self, text: str, expected: str | None) -> str:
        self.messages.append({"role": "user", "content": text})
        reply = self.adapter.complete(self.messages, expected)
        reply = "" if reply is None else str(reply)
        self.messages.append({"role": "assistant", "content": reply})
        return reply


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

    scope, uses_world = TRACK_SESSIONS[track]
    wanted = set(int(seed) for seed in seeds)
    rows = [row for row in load_suite(track, suites_dir) if int(row["seed"]) in wanted]
    if not rows:
        raise SuiteError(f"no rows for track {track} and seeds {sorted(wanted)}")

    per_task: list[dict] = []
    session: Session | None = None
    session_seed: int | None = None

    for row in rows:
        seed = int(row["seed"])
        if scope == "seed":
            if session is None or session_seed != seed:
                session = Session(adapter, system_prompt(seed if uses_world else None))
                session_seed = seed
        else:
            session = Session(adapter, system_prompt(seed if uses_world else None))
        assert session is not None

        answers: dict[str, str] = {}
        for turn in episode_turns(track, row):
            if turn["kind"] == "context":
                session.context(turn["content"])
            else:
                answers[turn["slot"]] = session.ask(turn["content"], turn["expected"])

        result = scoring.score_episode(track, row, answers)
        per_task.append(
            {
                "episode_id": row.get("episode_id") or row["window_id"],
                "covered": bool(result["covered"]),
                "scored": int(result["scored"]),
            }
        )

    n = len(per_task)
    covered = sum(1 for item in per_task if item["covered"])
    hits = sum(1 for item in per_task if item["covered"] and item["scored"])
    return {
        "framework": {
            "version": PROTOCOL,
            "prompt_version": PROMPT_VERSION,
            "scorer": SCORER,
            "task_sha256": {track: suite_sha(track, suites_dir)},
            "seeds": sorted(wanted),
            "bootstrap_seed": BOOTSTRAP_SEED,
        },
        "board": track,
        "n": n,
        "model": dict(model),
        "summary": {
            "value": round(hits / covered, 4) if covered else None,
            "coverage": round(covered / n, 4) if n else None,
            "hits": hits,
            "covered": covered,
        },
        "per_task": per_task,
    }


def report_name(track: str, model_id: str) -> str:
    return f"{track}__{model_id.replace('/', '_')}.json"


def write_report(report: dict, path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    return path
