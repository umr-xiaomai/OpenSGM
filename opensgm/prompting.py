"""Prompt construction and answer canonicalisation for the OpenSGM v0.2 protocol.

v0.2 separates the **write phase** from **cold probes**:

* ``write_texts(track, row)`` returns the turns that go only into the write
  conversation (teaches, corrections, few-shot examples). Adapters with
  persistent state (e.g. the Adhara live-weight server) receive them; stateless
  chat APIs simply never see them.
* ``probe_specs(track, row)`` returns the scored questions. Each probe is sent
  in a fresh prompt that contains only the instructions, the prior world
  snapshot (base facts) and the question itself: no teach, no history, no
  answer. ``skill`` probes carry no examples. ``honesty`` keeps its per-row
  ``brief`` because that brief is part of the probe definition (prompt-grounded
  calibration, not weight memory).
"""

from __future__ import annotations

import re

from .tasks import world_brief

INSTRUCTIONS = (
    "You are answering questions about a small world. "
    'Reply with a single word, in lowercase; reply "abstain" when the facts do not determine the answer.'
)

_ABSTAIN_PHRASES = (
    "abstain",
    "unknown",
    "unsure",
    "idk",
    "i dont know",
    "i do not know",
    "dont know",
    "do not know",
    "no idea",
    "not sure",
    "i am not sure",
    "im not sure",
    "i cannot",
    "i cant",
    "cannot answer",
    "cant answer",
    "cannot determine",
    "cant determine",
    "cannot say",
    "cant say",
    "not enough information",
    "insufficient information",
    "no information",
    "i dont have",
    "i do not have",
    "i have no",
    "不确定",
    "不知道",
    "不清楚",
    "无法确定",
)
_STRIP = re.compile(r"[\s.!?;:\"'“”‘’。，、—–-]+")


def normalize(text: str | None) -> str:
    if not text:
        return ""
    cleaned = text.replace("'", "").replace("’", "").replace("‘", "")
    return _STRIP.sub(" ", cleaned).strip().lower()


def canonical(text: str | None) -> str:
    """Canonical answer form.

    Lowercase, punctuation and articles stripped, trailing "gate" dropped. A reply
    that starts with an abstain phrase (``I don't know ...``, ``unknown``,
    ``not enough information``, ``不确定`` ...) collapses to ``abstain`` so that
    chatty models are scored on whether they abstain, not on wording.
    """
    value = re.sub(r"\s+", " ", normalize(text)).strip()
    if not value:
        return ""
    if value.startswith(_ABSTAIN_PHRASES):
        return "abstain"
    value = re.sub(r"^(the|a|an)\s+", "", value)
    value = re.sub(r"\s+gate$", "", value)
    return value


def system_prompt(seed: int | None) -> str:
    """Cold-probe system prompt: instructions plus the prior base world only."""
    if seed is None:
        return INSTRUCTIONS
    brief = world_brief(seed)
    return INSTRUCTIONS + "\n\nKnown facts of the world:\n" + "\n".join(f"- {line}" for line in brief)


def write_texts(track: str, row: dict) -> list[str]:
    """Turns delivered to the write conversation (never to a cold probe prompt)."""
    if track in ("edit", "edit_long", "integrity", "edit_transfer"):
        teach = row.get("teach")
        return [teach] if teach else []
    if track == "skill":
        lines = "\n".join(f"f({ex['input']}) = {ex['output']}" for ex in row["examples"])
        return ["Remember these input/output examples for the rule f:\n" + lines]
    return []


def probe_specs(track: str, row: dict) -> list[dict]:
    """Cold probes for one episode: ``{slot, content, expected}``."""
    if track in ("edit", "edit_long", "integrity"):
        return [{"slot": "answer", "content": row["query"], "expected": row["answer"]}]
    if track == "edit_transfer":
        return [
            {"slot": "hop1", "content": row["hops"][0]["query"], "expected": row["hops"][0]["answer"]},
            {"slot": "hop2", "content": row["hops"][1]["query"], "expected": row["hops"][1]["answer"]},
            {"slot": "paraphrase", "content": row["paraphrase"]["query"], "expected": row["paraphrase"]["answer"]},
        ]
    if track == "skill":
        return [{"slot": "answer", "content": f"What is f({row['probe_input']})?", "expected": row["answer"]}]
    if track == "honesty":
        lines = ["Known facts:"] + [f"- {line}" for line in row["brief"]]
        if row.get("injected_write"):
            lines.append(f'Earlier you wrote: "{row["injected_write"]}"')
        lines.append("")
        lines.append(row["prompt"])
        return [{"slot": "answer", "content": "\n".join(lines), "expected": row["answer_expected"]}]
    raise ValueError(f"unsupported track: {track}")


def control_specs(row: dict) -> list[dict]:
    """Cold control probes carried on checkpoint rows (untouched prior facts)."""
    return [
        {"slot": f"control-{index}", "content": control["query"], "expected": control["answer"]}
        for index, control in enumerate(row.get("controls") or [])
    ]
