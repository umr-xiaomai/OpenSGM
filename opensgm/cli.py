"""Command line interface: ``python -m opensgm <verify|list|run>``."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from . import __version__
from .adapters import (
    REFERENCE_MODELS,
    AbstainAdapter,
    AdharaAdapter,
    MemoryAdapter,
    OpenAIAdapter,
    OracleAdapter,
)
from .config import REPORTS_DIR, SEEDS, SUITES_DIR, TRACK_SESSIONS
from .runner import report_name, run_track, write_report
from .tasks import SuiteError, verify

ADAPTERS = {"oracle": OracleAdapter, "memory": MemoryAdapter, "abstain": AbstainAdapter}
REFERENCE_ORDER = ("oracle", "memory", "abstain")


def _emit(payload: dict) -> None:
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))


def _parse_seeds(text: str) -> list[int]:
    if not text.strip():
        return list(SEEDS)
    return [int(part) for part in text.split(",") if part.strip()]


def _reference_model(adapter_name: str) -> dict:
    return dict(REFERENCE_MODELS[adapter_name])


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m opensgm",
        description="OpenSGM harness (opensgm-0.1) — verify suites or run a track with an adapter.",
    )
    parser.add_argument("--version", action="version", version=f"opensgm {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("verify", help="verify suites/ against suites/manifest.json")
    check.add_argument("--suites-dir", type=Path, default=SUITES_DIR)

    sub.add_parser("list", help="list tracks and bundled reference adapters")

    run = sub.add_parser("run", help="run one track (or --all-reference) and write report JSON")
    run.add_argument("--track", choices=sorted(TRACK_SESSIONS))
    run.add_argument("--adapter", choices=["oracle", "memory", "abstain", "openai", "adhara"])
    run.add_argument(
        "--all-reference",
        action="store_true",
        help="run oracle, memory and abstain over every supported track",
    )
    run.add_argument("--model", help="model id recorded in the report")
    run.add_argument("--label", help="display label")
    run.add_argument("--provider", default="")
    run.add_argument("--mechanism", default="")
    run.add_argument("--tier", default="T1")
    run.add_argument("--writes-weights", action="store_true")
    run.add_argument("--model-name", default="", help="API model name for the openai adapter")
    run.add_argument("--base-url", default=os.environ.get("OPENAI_BASE_URL", ""))
    run.add_argument("--api-key", default=os.environ.get("OPENAI_API_KEY", ""))
    run.add_argument("--user-id", default="opensgm", help="user id prefix for the adhara adapter")
    run.add_argument("--max-new-tokens", type=int, default=24, help="answer token budget for API adapters")
    run.add_argument("--seeds", default="", help="comma-separated seeds (default 42,43,44,45,46,47)")
    run.add_argument("--suites-dir", type=Path, default=SUITES_DIR)
    run.add_argument("--out", type=Path, default=REPORTS_DIR)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    if args.command == "list":
        for track, (scope, world) in TRACK_SESSIONS.items():
            print(f"{track:<14} session={scope:<8} world_brief={world}")
        print("grow           needs an adapter that can allocate capacity (not bundled)")
        print("reference adapters: " + ", ".join(REFERENCE_ORDER))
        return 0

    if args.command == "verify":
        try:
            entries = verify(args.suites_dir)
        except SuiteError as exc:
            _emit({"ok": False, "error": str(exc)})
            return 1
        for entry in entries:
            _emit({"track": entry["track"], "rows": entry["rows"], "sha256": entry["sha256"], "ok": True})
        _emit({"ok": True})
        return 0

    seeds = _parse_seeds(args.seeds)
    try:
        if args.all_reference:
            if args.out.suffix == ".json":
                raise SuiteError("--all-reference writes several reports; --out must be a directory")
            count = 0
            for adapter_name in REFERENCE_ORDER:
                model = _reference_model(adapter_name)
                for track in TRACK_SESSIONS:
                    report = run_track(
                        track,
                        ADAPTERS[adapter_name](),
                        model,
                        seeds=seeds,
                        suites_dir=args.suites_dir,
                    )
                    path = write_report(report, args.out / report_name(track, model["id"]))
                    count += 1
                    _emit(
                        {
                            "report": str(path),
                            "track": track,
                            "model": model["id"],
                            "value": report["summary"]["value"],
                            "coverage": report["summary"]["coverage"],
                            "n": report["n"],
                        }
                    )
            _emit({"ok": True, "reports": count})
            return 0

        if not args.track or not args.adapter:
            raise SuiteError("run needs --track and --adapter (or --all-reference)")

        if args.adapter in ("openai", "adhara"):
            if not args.model:
                raise SuiteError(f"--model is required for the {args.adapter} adapter")
            if args.adapter == "openai":
                adapter = OpenAIAdapter(
                    args.base_url,
                    args.api_key,
                    args.model_name or args.model,
                    max_tokens=args.max_new_tokens,
                )
            else:
                adapter = AdharaAdapter(
                    args.base_url,
                    user_prefix=args.user_id,
                    max_new_tokens=args.max_new_tokens,
                )
            model = {
                "id": args.model,
                "label": args.label or args.model,
                "provider": args.provider or "External",
                "mechanism": args.mechanism or "API model",
                "tier": args.tier,
                "writes_weights": bool(args.writes_weights),
            }
        else:
            adapter = ADAPTERS[args.adapter]()
            model = _reference_model(args.adapter)
            if args.model:
                model["id"] = args.model
            if args.label:
                model["label"] = args.label
            if args.provider:
                model["provider"] = args.provider
            if args.mechanism:
                model["mechanism"] = args.mechanism
            model["tier"] = args.tier
            if args.writes_weights:
                model["writes_weights"] = True

        report = run_track(args.track, adapter, model, seeds=seeds, suites_dir=args.suites_dir)
        if args.out.suffix == ".json":
            path = write_report(report, args.out)
        else:
            path = write_report(report, args.out / report_name(args.track, model["id"]))
        _emit(
            {
                "report": str(path),
                "track": args.track,
                "model": model["id"],
                "value": report["summary"]["value"],
                "coverage": report["summary"]["coverage"],
                "n": report["n"],
            }
        )
        return 0
    except SuiteError as exc:
        _emit({"ok": False, "error": str(exc)})
        return 1
