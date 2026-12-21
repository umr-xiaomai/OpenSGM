"""Deterministic synthetic world shared by the OpenSGM task suites.

Everything the suites ask about comes from one small, seeded world so that the
Edit, Transfer, Growth, Integrity and Honesty tracks share the same ground
truth:

* one global fact: which route is open;
* twelve route → gate facts ("the west route leads to the harbor gate");
* seventy-two person → route facts (48 training people, 24 held-out people).

No external text, no model output and no network access is involved.
"""

from __future__ import annotations

import random

SEED_BASE = 20261020
SEEDS = (42, 43, 44, 45, 46, 47)
HELD_OUT_SEEDS = (45, 46, 47)

ROUTES = (
    "west",
    "east",
    "north",
    "south",
    "amber",
    "slate",
    "ivory",
    "cobalt",
    "upper",
    "lower",
    "inner",
    "outer",
)

GATES = (
    "harbor",
    "bridge",
    "terrace",
    "cloister",
    "orchard",
    "wharf",
    "garden",
    "cistern",
    "belfry",
    "tower",
    "hall",
    "court",
)

PEOPLE = (
    "Mira",
    "Bram",
    "Tessa",
    "Owen",
    "Nils",
    "Juno",
    "Kira",
    "Emil",
    "Sora",
    "Dax",
    "Lena",
    "Ivo",
    "Pia",
    "Rafe",
    "Yuki",
    "Gale",
    "Noor",
    "Theo",
    "Anya",
    "Kai",
    "Rhea",
    "Milo",
    "Zara",
    "Sven",
    "Tara",
    "Otto",
    "Vera",
    "Hugo",
    "Lark",
    "Emri",
    "Nora",
    "Tobin",
    "Sela",
    "Arno",
    "Wren",
    "Imani",
    "Dara",
    "Felix",
    "Greta",
    "Rune",
    "Maya",
    "Cato",
    "Bly",
    "Oona",
    "Rhys",
    "Alba",
    "Kenji",
    "Lior",
    "Sana",
    "Piotr",
    "Hana",
    "Dorian",
    "Esen",
    "Jules",
    "Marisol",
    "Nico",
    "Priya",
    "Quinn",
    "Soren",
    "Tala",
    "Umar",
    "Vivi",
    "Wade",
    "Xena",
    "Yara",
    "Asta",
    "Bennet",
    "Celia",
    "Devon",
    "Eira",
    "Fyodor",
    "Hiro",
)

assert len(PEOPLE) == 72, len(PEOPLE)
TRAIN_PEOPLE = PEOPLE[:48]
HELDOUT_PEOPLE = PEOPLE[48:]

Key = tuple[str, ...]


def stable_seed(*parts: object) -> int:
    """FNV-1a over the string form of every part (stable across runs and platforms)."""
    digest = 2166136261
    for part in parts:
        for byte in str(part).encode("utf-8"):
            digest = ((digest ^ byte) * 16777619) & 0xFFFFFFFF
        digest = ((digest ^ 0x1F) * 16777619) & 0xFFFFFFFF
    return digest


def rng_for(*parts: object) -> random.Random:
    return random.Random(stable_seed(*parts))


class World:
    """Base snapshot of the synthetic world for one seed."""

    def __init__(self, seed: int) -> None:
        self.seed = seed
        rng = rng_for("world", seed)
        self.open_route: str = rng.choice(ROUTES)
        gates = list(GATES)
        rng.shuffle(gates)
        self.gate_of: dict[str, str] = dict(zip(ROUTES, gates))
        routes = list(ROUTES) * (len(PEOPLE) // len(ROUTES))
        rng.shuffle(routes)
        self.route_of: dict[str, str] = dict(zip(PEOPLE, routes))

    # -- fact keys ----------------------------------------------------------
    def fact_keys(self) -> list[Key]:
        return (
            [("open",)]
            + [("gate", route) for route in ROUTES]
            + [("route", person) for person in PEOPLE]
        )

    def value_of(self, key: Key) -> str:
        kind = key[0]
        if kind == "open":
            return self.open_route
        if kind == "gate":
            return self.gate_of[key[1]]
        if kind == "route":
            return self.route_of[key[1]]
        raise KeyError(key)

    def snapshot(self) -> dict[Key, str]:
        return {key: self.value_of(key) for key in self.fact_keys()}

    @staticmethod
    def vocabulary(key: Key) -> tuple[str, ...]:
        return GATES if key[0] == "gate" else ROUTES

    # -- language -----------------------------------------------------------
    @staticmethod
    def query(key: Key) -> str:
        kind = key[0]
        if kind == "open":
            return "Which route is open?"
        if kind == "gate":
            return f"Which gate does the {key[1]} route lead to?"
        if kind == "route":
            return f"Which route does {key[1]} take?"
        raise KeyError(key)

    @staticmethod
    def teach(key: Key, value: str, *, correction: bool = False, previous: str | None = None) -> str:
        kind = key[0]
        if kind == "open":
            if correction and previous is not None:
                return f"Correction: the {previous} route is closed; the {value} route is open."
            return f"The {value} route is open."
        if kind == "gate":
            if correction:
                return f"Correction: the {key[1]} route now leads to the {value} gate."
            return f"The {key[1]} route leads to the {value} gate."
        if kind == "route":
            if correction:
                return f"Correction: {key[1]} now takes the {value} route."
            return f"{key[1]} takes the {value} route."
        raise KeyError(key)

    @staticmethod
    def template(key: Key) -> str:
        return {"open": "route_open.v1", "gate": "gate_of.v1", "route": "route_of.v1"}[key[0]]
