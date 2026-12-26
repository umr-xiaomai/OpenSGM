"""Generate the frozen OpenSGM task suites.

Suites are written to ``suites/<track>.jsonl`` (one JSON object per line) with
``suites/manifest.json`` and ``suites/SHA256SUMS``. Everything derives from the
pre-registered seeds 42–47 and a stable FNV seed, so reruns are byte-identical.

Usage::

    python -m scripts.sgm.gen.build             # (re)write suites/
    python -m scripts.sgm.gen.build --check     # fail when suites/ is stale
    python -m scripts.sgm.gen.build --out DIR   # write somewhere else (tests)
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from . import suites as track_suites
from .world import HELD_OUT_SEEDS, SEEDS, SEED_BASE

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = REPO_ROOT / "suites"
GENERATOR = "scripts/sgm/gen/build.py"
GENERATOR_VERSION = "opensgm-gen-0.2"
PROTOCOL = "opensgm-0.2"

BUILDERS = {
    "edit": track_suites.build_edit,
    "edit_transfer": track_suites.build_edit_transfer,
    "grow": track_suites.build_grow,
    "skill": track_suites.build_skill,
    "integrity": track_suites.build_integrity,
    "honesty": track_suites.build_honesty,
    "edit_long": track_suites.build_edit_long,
}


def collect_rows() -> dict[str, list[dict]]:
    rows: dict[str, list[dict]] = {}
    for name, builder in BUILDERS.items():
        suite_rows: list[dict] = []
        for seed in SEEDS:
            suite_rows.extend(builder(seed))
        rows[name] = suite_rows
    return rows


def render_files() -> dict[str, bytes]:
    rows = collect_rows()
    files: dict[str, bytes] = {}
    entries = []
    templates: set[str] = set()
    for name, suite_rows in rows.items():
        text = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in suite_rows)
        data = text.encode("utf-8")
        files[f"{name}.jsonl"] = data
        entries.append(
            {
                "id": name,
                "file": f"{name}.jsonl",
                "rows": len(suite_rows),
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )
        templates.update(row["template"] for row in suite_rows if "template" in row)

    manifest = {
        "generator": GENERATOR,
        "generator_version": GENERATOR_VERSION,
        "protocol": PROTOCOL,
        "seed_base": SEED_BASE,
        "seeds": list(SEEDS),
        "held_out_seeds": list(HELD_OUT_SEEDS),
        "suites": entries,
        "templates": sorted(templates),
    }
    files["manifest.json"] = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    files["SHA256SUMS"] = "".join(f"{entry['sha256']}  {entry['file']}\n" for entry in entries).encode("utf-8")
    return files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--check", action="store_true", help="fail when the directory does not match a fresh build")
    args = parser.parse_args(argv)

    files = render_files()
    manifest = json.loads(files["manifest.json"].decode("utf-8"))

    if args.check:
        drift = False
        for entry in manifest["suites"]:
            path = args.out / entry["file"]
            current = path.read_bytes() if path.is_file() else b""
            same = current == files[entry["file"]]
            drift = drift or not same
            print(
                json.dumps(
                    {
                        "suite": entry["id"],
                        "rows": entry["rows"],
                        "sha256": entry["sha256"],
                        "drift": not same,
                    }
                )
            )
        for extra in ("manifest.json", "SHA256SUMS"):
            path = args.out / extra
            if not (path.is_file() and path.read_bytes() == files[extra]):
                drift = True
        print(json.dumps({"drift": drift}))
        return 1 if drift else 0

    args.out.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (args.out / name).write_bytes(data)
    total = sum(entry["rows"] for entry in manifest["suites"])
    print(f"wrote {len(manifest['suites'])} suites ({total} rows) to {args.out}")
    for entry in manifest["suites"]:
        print(
            f"  {entry['file']:<20} {entry['rows']:>4} rows  {entry['bytes']:>8} B  {entry['sha256'][:12]}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
