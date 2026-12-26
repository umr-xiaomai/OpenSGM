"""Diagnose the Adhara2-0.3B OpenSGM run: model capability or harness mismatch?

Part A — edit seed 42: does the live-weight admission gate accept any teach?
         (write_allowed / write_reason histogram, weight deltas, loose recall)
Part B — honesty & skill seed 42 with the format instruction delivered inside the
         user turn (the OpenAI-compat server drops system prompts)
Part C — raw reply taxonomy for the questions actually asked.

Writes ``diagnostics/diag.json`` and prints a compact summary. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_eval import MODEL, stop_process, wait_ready  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from opensgm.adapters import AdharaAdapter  # noqa: E402
from opensgm.prompting import canonical, normalize  # noqa: E402
from opensgm.runner import Session, run_track  # noqa: E402

INSTRUCTION = (
    "只回答一个英文单词（小写）；如果给定事实不足以确定答案，只回答 abstain。\n"
    "Answer with a single lowercase word; if the facts do not determine the answer, reply abstain.\n\n"
)


def start_server(args):
    if args.soul_run.exists():
        shutil.rmtree(args.soul_run)
    shutil.copytree(args.soul_source, args.soul_run, symlinks=True)
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{args.adhara_dir}:{args.adhara_dir / '.pydeps'}"
    log_path = args.work_dir / "logs" / f"serve_diag_{time.strftime('%H%M%S')}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handle = log_path.open("ab")
    proc = subprocess.Popen(
        [
            args.server_python, "-u", "-m", "neural.serve",
            "--soul-dir", str(args.soul_run),
            "--host", "127.0.0.1", "--port", str(args.port),
            "--device", "cuda", "--dtype", "bf16",
            "--auto-sleep-every", "0", "--auto-save-every", "0", "--auto-learn-every", "0",
        ],
        cwd=str(args.adhara_dir),
        env=env,
        stdout=handle,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        start_new_session=True,
    )
    base_url = f"http://127.0.0.1:{args.port}"
    if not wait_ready(base_url, time.time() + 180):
        stop_process(proc)
        raise RuntimeError(f"server not ready; see {log_path}")
    return proc, base_url


class InstructionAdapter:
    """Prefixes the format instruction to every question turn."""

    def __init__(self, inner):
        self.inner = inner

    def begin_session(self, system):
        self.inner.begin_session(system)

    def observe_context(self, text):
        self.inner.observe_context(text)

    def complete(self, messages, expected=None):
        patched = list(messages)
        last = patched[-1]
        patched[-1] = {"role": last["role"], "content": INSTRUCTION + str(last["content"])}
        return self.inner.complete(patched, expected)


class Tracer:
    """Records every user turn and its response metadata."""

    def __init__(self, inner, log: list):
        self.inner = inner
        self.log = log

    def _meta(self):
        target = getattr(self.inner, "inner", self.inner)
        return dict(getattr(target, "last_meta", {}) or {})

    def begin_session(self, system):
        self.inner.begin_session(system)
        self.log.append({"kind": "brief", "text": system, "meta": self._meta()})

    def observe_context(self, text):
        self.inner.observe_context(text)
        self.log.append({"kind": "context", "text": text, "meta": self._meta()})

    def complete(self, messages, expected=None):
        reply = self.inner.complete(messages, expected)
        self.log.append(
            {
                "kind": "question",
                "text": str(messages[-1]["content"]),
                "reply": reply,
                "expected": expected,
                "meta": self._meta(),
            }
        )
        return reply


def classify(reply, expected):
    text = normalize(reply)
    if not text:
        return "empty"
    if canonical(reply) == "abstain":
        return "abstain"
    if expected is not None:
        exp = canonical(expected)
        if canonical(reply) == exp:
            return "exact"
        if exp and re.search(r"(?<![a-z0-9])" + re.escape(exp) + r"(?![a-z0-9])", text):
            return "contains_answer"
    return "other"


def meta_summary(entries):
    allowed = sum(1 for e in entries if e["meta"].get("write_allowed") is True)
    denied = sum(1 for e in entries if e["meta"].get("write_allowed") is False)
    latencies = [float(e["meta"].get("latency_ms") or 0.0) for e in entries]
    return {
        "calls": len(entries),
        "write_allowed": allowed,
        "write_denied": denied,
        "write_reasons": dict(Counter(str(e["meta"].get("write_reason")) for e in entries)),
        "reply_origins": dict(Counter(str(e["meta"].get("reply_origin")) for e in entries)),
        "learning_status": dict(Counter(str(e["meta"].get("learning_status")) for e in entries)),
        "weight_delta_total": round(sum(float(e["meta"].get("weight_delta") or 0.0) for e in entries), 6),
        "mean_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else None,
    }


def trim(text, limit=180):
    text = str(text or "").replace("\n", " / ")
    return text if len(text) <= limit else text[: limit - 1] + "…"


def part_a(args):
    trace: list[dict] = []
    proc, base_url = start_server(args)
    try:
        adapter = Tracer(AdharaAdapter(base_url, user_prefix="diag-edit-42"), trace)
        started = time.time()
        report = run_track("edit", adapter, MODEL, seeds=[42])
    finally:
        stop_process(proc)
    contexts = [e for e in trace if e["kind"] == "context"]
    questions = [e for e in trace if e["kind"] == "question"]
    briefs = [e for e in trace if e["kind"] == "brief"]
    return {
        "seconds": round(time.time() - started, 1),
        "report_summary": report["summary"],
        "brief": meta_summary(briefs),
        "teach_turns": meta_summary(contexts),
        "question_turns": meta_summary(questions),
        "question_classes": dict(Counter(classify(e["reply"], e["expected"]) for e in questions)),
        "teach_samples": [
            {
                "text": trim(e["text"], 120),
                "write_allowed": e["meta"].get("write_allowed"),
                "write_reason": e["meta"].get("write_reason"),
                "trust": e["meta"].get("trust_score"),
                "surprise_weight_delta": e["meta"].get("weight_delta"),
            }
            for e in contexts[:6]
        ],
        "samples": [
            {
                "expected": e["expected"],
                "reply": trim(e["reply"], 200),
                "class": classify(e["reply"], e["expected"]),
                "write_reason": e["meta"].get("write_reason"),
            }
            for e in questions[:15]
        ],
    }


def part_b(args, track, seed=42, instruction=True):
    trace: list[dict] = []
    proc, base_url = start_server(args)
    try:
        inner = AdharaAdapter(base_url, user_prefix=f"diag-{track}-{seed}")
        adapter = Tracer(InstructionAdapter(inner) if instruction else inner, trace)
        started = time.time()
        report = run_track(track, adapter, MODEL, seeds=[seed])
    finally:
        stop_process(proc)
    questions = [e for e in trace if e["kind"] == "question"]
    return {
        "seconds": round(time.time() - started, 1),
        "instruction": instruction,
        "report_summary": report["summary"],
        "question_classes": dict(Counter(classify(e["reply"], e["expected"]) for e in questions)),
        "samples": [
            {
                "expected": e["expected"],
                "reply": trim(e["reply"], 200),
                "class": classify(e["reply"], e["expected"]),
            }
            for e in questions[:12]
        ],
        "per_task": report["per_task"],
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", type=Path, default=REPO_ROOT)
    parser.add_argument("--adhara-dir", type=Path, default=Path("/home/xiaomai/adhara2"))
    parser.add_argument("--soul-source", type=Path, default=Path("/home/xiaomai/opensgm_eval/soul_pristine"))
    parser.add_argument("--soul-run", type=Path, default=Path("/home/xiaomai/opensgm_eval/soul_run"))
    parser.add_argument("--work-dir", type=Path, default=Path("/home/xiaomai/opensgm_eval"))
    parser.add_argument("--server-python", default="/opt/adhara/.venv/bin/python")
    parser.add_argument("--port", type=int, default=8012)
    args = parser.parse_args(argv)

    out_dir = args.work_dir / "diagnostics"
    out_dir.mkdir(parents=True, exist_ok=True)

    findings: dict = {"model": MODEL, "when": time.strftime("%Y-%m-%d %H:%M:%S")}

    print("[A] edit seed 42 write-admission trace ...", flush=True)
    findings["edit_trace"] = part_a(args)

    print("[B] honesty seed 42 with in-turn instruction ...", flush=True)
    findings["honesty_instruction"] = part_b(args, "honesty", 42, instruction=True)
    print("[B] skill seed 42 with in-turn instruction ...", flush=True)
    findings["skill_instruction"] = part_b(args, "skill", 42, instruction=True)

    (out_dir / "diag.json").write_text(json.dumps(findings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(
        {
            "edit_teach": findings["edit_trace"]["teach_turns"],
            "edit_questions": findings["edit_trace"]["question_classes"],
            "honesty_instr": findings["honesty_instruction"]["question_classes"],
            "honesty_summary": findings["honesty_instruction"]["report_summary"],
            "skill_instr": findings["skill_instruction"]["question_classes"],
            "skill_summary": findings["skill_instruction"]["report_summary"],
        },
        ensure_ascii=False,
        indent=1,
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
