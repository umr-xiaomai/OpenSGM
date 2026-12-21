"""Aggregate OpenSGM report artifacts into the static leaderboard payload.

Reads the payload template (``scripts/sgm/payload.json``) and every report JSON in
the reports directory, then writes ``src/data/opensgm.generated.json`` — the only
data source of the site.

Rules (mirrors the frozen protocol in docs/OPENSGM.md):

* A report is only aggregated when its ``framework.version`` equals the payload's
  ``benchmark.framework``; stale runs are ignored and their board stays pending.
* ``value`` is accuracy over **covered** episodes; ``coverage`` is the covered
  share of all episodes. Rejected edits stay in the denominator.
* CIs are 95% bootstrap intervals (1,000 draws, fixed seed). For a binary outcome
  the bootstrap distribution over ``k`` episodes is ``Binomial(k, p)``.
* The ``overall`` board is derived, never reported: equal-weight mean over the
  tracks a model is scored on, minimum three of five (Transfer is a subset of
  Edit and is not double-counted).

Usage::

    python scripts/sgm/build_site_data.py              # write the payload
    python scripts/sgm/build_site_data.py --check      # fail if the payload is stale
"""

from __future__ import annotations

import argparse
import copy
import json
import random
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PAYLOAD = REPO_ROOT / "scripts" / "sgm" / "payload.json"
DEFAULT_REPORTS = REPO_ROOT / "reports" / "opensgm"
DEFAULT_OUT = REPO_ROOT / "src" / "data" / "opensgm.generated.json"

TRACK_IDS = ("edit", "edit_transfer", "grow", "skill", "integrity", "honesty", "edit_long")
COMPOSITE_TRACKS = ("edit", "grow", "skill", "integrity", "honesty")
COMPOSITE_MIN_TRACKS = 3
BOOTSTRAP_DRAWS = 1000


def percentile(sorted_values: list[float], q: float) -> float:
    index = min(len(sorted_values) - 1, max(0, round(q * (len(sorted_values) - 1))))
    return sorted_values[index]


def bootstrap_ci(tracks: list[tuple[int, float]], seed: int) -> list[float]:
    """95% bootstrap interval for a mean of per-track accuracies over covered episodes."""
    rng = random.Random(seed)
    means = sorted(
        sum(rng.binomialvariate(k, p) / k for k, p in tracks) / len(tracks)
        for _ in range(BOOTSTRAP_DRAWS)
    )
    return [round(percentile(means, 0.025), 4), round(percentile(means, 0.975), 4)]


def load_reports(reports_dir: Path) -> list[dict]:
    return [json.loads(path.read_text(encoding="utf-8")) for path in sorted(Path(reports_dir).glob("*.json"))]


def score_report(report: dict, framework: str, seed: int) -> dict | None:
    if report.get("framework", {}).get("version") != framework:
        return None
    tasks = report.get("per_task") or []
    if not tasks or report.get("n") != len(tasks):
        return None
    covered = sum(1 for task in tasks if task.get("covered"))
    if not covered:
        return None
    hits = sum(1 for task in tasks if task.get("covered") and task.get("scored") == 1)
    model = report.get("model") or {}
    if not model.get("id"):
        return None
    value = hits / covered
    return {
        "model": model,
        "n": len(tasks),
        "covered": covered,
        "hits": hits,
        "value": value,
        "coverage": covered / len(tasks),
        "ci": bootstrap_ci([(covered, value)], seed),
    }


def base_row(model: dict, model_id: str) -> dict:
    return {
        "id": model_id,
        "label": model.get("label", model_id),
        "provider": model.get("provider", "Independent"),
        "mechanism": model.get("mechanism", ""),
        "tier": model.get("tier", "T1"),
        "writesWeights": bool(model.get("writes_weights")),
    }


def make_row(scored: dict) -> dict:
    model = scored["model"]
    row = base_row(model, model["id"])
    row.update(
        {
            "value": round(scored["value"], 4),
            "ci": scored["ci"],
            "coverage": round(scored["coverage"], 4),
            "n": scored["n"],
        }
    )
    return row


def composite_rows(track_scored: dict[str, dict[str, dict]], seed: int) -> list[dict]:
    model_ids = sorted({model_id for scored in track_scored.values() for model_id in scored})
    rows = []
    for model_id in model_ids:
        present = [track_scored[tid][model_id] for tid in COMPOSITE_TRACKS if model_id in track_scored[tid]]
        if len(present) < COMPOSITE_MIN_TRACKS:
            continue
        row = base_row(present[0]["model"], model_id)
        row.update(
            {
                "value": round(sum(item["value"] for item in present) / len(present), 4),
                "ci": bootstrap_ci([(item["covered"], item["value"]) for item in present], seed),
                "coverage": round(sum(item["covered"] for item in present) / sum(item["n"] for item in present), 4),
                "n": sum(item["n"] for item in present),
            }
        )
        rows.append(row)
    return sorted(rows, key=lambda row: (-row["value"], row["id"]))


def aggregate(payload: dict, reports: list[dict]) -> dict:
    framework = payload["benchmark"]["framework"]
    seed = int(payload.get("bootstrapSeed", 20261022))

    by_board: dict[str, dict[str, dict]] = {tid: {} for tid in TRACK_IDS}
    aggregated = 0
    for report in reports:
        scored = score_report(report, framework, seed)
        if scored is None:
            continue
        board = report.get("board")
        if board not in by_board:
            continue
        by_board[board][scored["model"]["id"]] = scored
        aggregated += 1

    boards = []
    for template in payload["boards"]:
        board = copy.deepcopy(template)
        if board["id"] == "overall":
            rows = composite_rows(by_board, seed)
        else:
            scored = by_board.get(board["id"], {})
            rows = sorted(
                (make_row(item) for item in scored.values()),
                key=lambda row: (-row["value"], row["id"]),
            )
        if rows:
            board.pop("state", None)
            board["rows"] = rows
        else:
            board["state"] = "pending"
            board.pop("rows", None)
        boards.append(board)

    out = copy.deepcopy(payload)
    out["boards"] = boards
    out["_generated"] = {
        "tool": "scripts/sgm/build_site_data.py",
        "reports": aggregated,
    }
    return out


def render(payload: dict, reports: list[dict]) -> str:
    return json.dumps(aggregate(payload, reports), indent=2, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--payload", type=Path, default=DEFAULT_PAYLOAD)
    parser.add_argument("--reports", type=Path, default=DEFAULT_REPORTS)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--check", action="store_true", help="fail unless --out matches a fresh aggregation")
    args = parser.parse_args(argv)

    payload = json.loads(args.payload.read_text(encoding="utf-8"))
    reports = load_reports(args.reports)
    text = render(payload, reports)

    if args.check:
        current = args.out.read_text(encoding="utf-8") if args.out.is_file() else ""
        if current != text:
            print(f"out of date: {args.out} (rerun without --check)")
            return 1
        print(f"up to date: {args.out} ({len(reports)} reports)")
        return 0

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8")
    data = json.loads(text)
    pending = [board["id"] for board in data["boards"] if board.get("state") == "pending"]
    print(
        f"wrote {args.out} from {len(reports)} reports; "
        f"pending boards: {', '.join(pending) or 'none'}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
