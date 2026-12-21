"""Frozen OpenSGM protocol constants (mirrors docs/OPENSGM.md)."""

from __future__ import annotations

from pathlib import Path

from . import PROMPT_VERSION, PROTOCOL, SCORER  # noqa: F401  (re-exported)

SEEDS = (42, 43, 44, 45, 46, 47)
HELD_OUT_SEEDS = (45, 46, 47)
BOOTSTRAP_SEED = 20261022
BOOTSTRAP_DRAWS = 1000
TIERS = ("T1", "T2", "T3")

REPO_ROOT = Path(__file__).resolve().parents[1]
SUITES_DIR = REPO_ROOT / "suites"
REPORTS_DIR = REPO_ROOT / "reports" / "opensgm"

#: (session scope, whether the base world snapshot is in the system prompt)
TRACK_SESSIONS = {
    "edit": ("seed", True),
    "edit_long": ("seed", True),
    "integrity": ("seed", True),
    "edit_transfer": ("episode", True),
    "honesty": ("episode", False),
    "skill": ("episode", False),
}

#: The grow track needs an adapter that can allocate capacity. None of the bundled
#: reference adapters can, so the runner refuses it instead of scoring a proxy.
GROW_UNSUPPORTED = (
    "the grow track needs an adapter that can allocate capacity; none of the bundled "
    "reference adapters can, so no grow report is produced"
)
