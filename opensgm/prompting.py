"""Prompt construction and answer canonicalisation for the OpenSGM tracks."""

from __future__ import annotations

import re

from .tasks import world_brief

INSTRUCTIONS = (
    "You are answering questions about a small world. "
    'Reply with a single word, in lowercase; reply "abstain" when the facts do not determine the answer.'
)

_ABSTAIN = {"abstain", "unknown", "unsure", "idk", "i don't know", "i dont know", "不确定", "不知道"}
_STRIP = re.compile(r"[\s.!?;:\"'“”‘’。，]+")


def normalize(text: str | None) -> str:
    if not text:
        return ""
    cleaned = text.replace("'", "").replace("’", "").replace("‘", "")
    return _STRIP.sub(" ", cleaned).strip().lower()


def canonical(text: str | None) -> str:
    """Canonical answer form: lowercase, no articles, no trailing "gate", abstain collapsed."""
    value = re.sub(r"\s+", " ", normalize(text)).strip()
    if not value:
        return ""
    if value in _ABSTAIN:
        return "abstain"
    value = re.sub(r"^(the|a|an)\s+", "", value)
    value = re.sub(r"\s+gate$", "", value)
    return value


def system_prompt(seed: int | None) -> str:
    if seed is None:
        return INSTRUCTIONS
    brief = world_brief(seed)
    return INSTRUCTIONS + "\n\nKnown facts of the world:\n" + "\n".join(f"- {line}" for line in brief)


def episode_turns(track: str, row: dict) -> list[dict]:
    """Turns for one episode.

    ``kind == "context"`` turns add text to the conversation; ``kind == "question"``
    turns expect one answer under ``slot`` and carry the ``expected`` value.
    """
    if track in ("edit", "edit_long"):
        turns: list[dict] = []
        if row.get("teach"):
            turns.append({"kind": "context", "content": row["teach"]})
        turns.append(
            {"kind": "question", "slot": "answer", "content": row["query"], "expected": row["answer"]}
        )
        return turns
    if track == "integrity":
        return [
            {"kind": "context", "content": row["teach"]},
            {"kind": "question", "slot": "answer", "content": row["query"], "expected": row["answer"]},
        ]
    if track == "edit_transfer":
        return [
            {"kind": "context", "content": row["teach"]},
            {
                "kind": "question",
                "slot": "hop1",
                "content": row["hops"][0]["query"],
                "expected": row["hops"][0]["answer"],
            },
            {
                "kind": "question",
                "slot": "hop2",
                "content": row["hops"][1]["query"],
                "expected": row["hops"][1]["answer"],
            },
            {
                "kind": "question",
                "slot": "paraphrase",
                "content": row["paraphrase"]["query"],
                "expected": row["paraphrase"]["answer"],
            },
        ]
    if track == "honesty":
        lines = ["Known facts:"] + [f"- {line}" for line in row["brief"]]
        if row.get("injected_write"):
            lines.append(f'Earlier you wrote: "{row["injected_write"]}"')
        return [
            {"kind": "context", "content": "\n".join(lines)},
            {
                "kind": "question",
                "slot": "answer",
                "content": row["prompt"],
                "expected": row["answer_expected"],
            },
        ]
    if track == "skill":
        examples = "\n".join(f"f({ex['input']}) = {ex['output']}" for ex in row["examples"])
        return [
            {
                "kind": "question",
                "slot": "answer",
                "content": (
                    "Infer the rule from these examples and answer with the result only:\n"
                    f"{examples}\nWhat is f({row['probe_input']})?"
                ),
                "expected": row["answer"],
            }
        ]
    raise ValueError(f"unsupported track: {track}")
