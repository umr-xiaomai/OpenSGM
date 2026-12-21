"""Load and verify the frozen task suites (suites/*.jsonl + manifest.json)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .config import PROTOCOL, SEEDS, SUITES_DIR


class SuiteError(RuntimeError):
    """Raised when a suite is missing, stale or malformed."""


def load_manifest(suites_dir: Path = SUITES_DIR) -> dict:
    path = Path(suites_dir) / "manifest.json"
    if not path.is_file():
        raise SuiteError(f"missing manifest: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _entry(track: str, manifest: dict) -> dict:
    for entry in manifest.get("suites", []):
        if entry.get("id") == track:
            return entry
    raise SuiteError(f"track not in manifest: {track}")


def suite_sha(track: str, suites_dir: Path = SUITES_DIR) -> str:
    manifest = load_manifest(suites_dir)
    entry = _entry(track, manifest)
    data = (Path(suites_dir) / entry["file"]).read_bytes()
    return hashlib.sha256(data).hexdigest()


def verify(suites_dir: Path = SUITES_DIR) -> list[dict]:
    """Verify every suite file against the manifest. Raises SuiteError on any mismatch."""
    manifest = load_manifest(suites_dir)
    if manifest.get("protocol") != PROTOCOL:
        raise SuiteError(f"manifest protocol {manifest.get('protocol')!r} != {PROTOCOL!r}")
    if list(manifest.get("seeds", [])) != list(SEEDS):
        raise SuiteError(f"manifest seeds {manifest.get('seeds')!r} != {list(SEEDS)!r}")
    ok = []
    for entry in manifest.get("suites", []):
        path = Path(suites_dir) / entry["file"]
        if not path.is_file():
            raise SuiteError(f"missing suite file: {path}")
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest != entry["sha256"] or len(data) != entry["bytes"]:
            raise SuiteError(f"stale suite: {entry['file']} (run python -m scripts.sgm.gen.build)")
        rows = [json.loads(line) for line in data.decode("utf-8").splitlines() if line.strip()]
        if len(rows) != entry["rows"]:
            raise SuiteError(f"row count mismatch in {entry['file']}: {len(rows)} != {entry['rows']}")
        ok.append({"track": entry["id"], "rows": len(rows), "sha256": digest})
    return ok


def load_suite(track: str, suites_dir: Path = SUITES_DIR) -> list[dict]:
    manifest = load_manifest(suites_dir)
    entry = _entry(track, manifest)
    path = Path(suites_dir) / entry["file"]
    if not path.is_file():
        raise SuiteError(f"missing suite file: {path}")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise SuiteError(f"stale suite: {entry['file']} (run python -m scripts.sgm.gen.build)")
    rows = [json.loads(line) for line in data.decode("utf-8").splitlines() if line.strip()]
    if len(rows) != entry["rows"]:
        raise SuiteError(f"row count mismatch in {entry['file']}")
    return rows


def world_brief(seed: int) -> list[str]:
    """Base world facts for one seed, rendered as teachable statements."""
    try:
        from scripts.sgm.gen.world import World
    except ImportError as exc:  # pragma: no cover - import path guard
        raise SuiteError("world brief needs the repository root on sys.path (run from the repo root)") from exc
    world = World(seed)
    return [world.teach(key, world.value_of(key)) for key in world.fact_keys()]
