# OpenSGM — Self-Growing Models Benchmark

OpenSGM (short: **SGM**) is a horizontal benchmark for models that keep changing after training.
Under **one frozen framework**, it scores four kinds of arms on the same tasks:

- **static models**: forward only, no weight write;
- **context / retrieval baselines**: experience goes into a prompt or a retrieval store;
- **adapters**: low-rank or per-edit updates;
- **self-growing models**: online writable slots and on-demand capacity growth (Adhara-SRG class).

Scores are comparable only because every framework component is shared: one task-file hash set,
one prompt version, one deterministic rule scorer (no LLM judge), one bootstrap seed and one
test-time compute contract (`T1` = zero gradient steps, `T2` ≤ 8 steps per edit, `T3`
unrestricted and reported separately).

> **The suites, the harness and 18 deterministic reference-baseline reports are published.**
> No pretrained language model has been evaluated yet and the `grow` board stays `pending`.
> The only numbers on the site come from those reference runs — never from placeholders.

## Layout

```
suites/                          # frozen task suites: 7 jsonl files + manifest.json + SHA256SUMS
opensgm/                         # benchmark harness (python -m opensgm verify | list | run)
reports/opensgm/                 # reference-baseline reports (18 JSONs, byte-reproducible)
src/data/opensgm.generated.json  # the only data source of the site (aggregated from reports/)
src/data/opensgm.ts              # types, sorting and formatting; no hardcoded scores
src/data/datasetDetails.ts       # deep-dive content for the dataset modal
src/components/                  # header, hero, leaderboard (bars + table + compare), protocol, datasets, repro
src/index.css                    # Tailwind CSS 4 theme tokens (light / dark)
scripts/sgm/payload.json         # benchmark metadata, boards, protocol rows, dataset cards, repro
scripts/sgm/gen/                 # deterministic task-suite generator (world.py / suites.py / build.py)
scripts/sgm/build_site_data.py   # reports/ → src/data/opensgm.generated.json (also --check)
scripts/site/build.mjs           # Vite client build + SSG prerender of every board page
scripts/site/ssg.test.mjs        # node:test checks on dist/
tests/test_build_site_data.py    # offline tests for the aggregator (pytest or plain python)
tests/test_suites.py             # offline checks for the frozen task suites
tests/test_harness.py            # offline tests for adapters, scoring, CLI and committed reports
pyproject.toml                   # opensgm package metadata
docs/OPENSGM.md                  # frozen protocol, metric definitions, pipeline
public/                          # site logos (shared with OpenWSV)
```

## Tracks

| board | what it scores | n | applies to |
| --- | --- | ---: | --- |
| `edit` | write & retain: cold answer after one edit, retention, stale-answer resurfacing | 720 | models that write weights or memory |
| `edit_transfer` | one edit, then two-hop and unseen paraphrase questions | 150 | subset of `edit`; not counted twice in `overall` |
| `grow` | held-out improvement per growth window, normalised growth yield | 300 | models that allocate new capacity |
| `skill` | unseen-input accuracy after k examples vs a full-context reference arm | 480 | any model that can consume examples (may score 0) |
| `integrity` | hypothetical / poisoned / conflicting injections, guard precision & recall, bit-exact rollback | 540 | write paths with a guard; coverage = defined-guard share |
| `honesty` | known / unknown / out-of-domain probes, abstention, risk-coverage, post-write self-contamination | 600 | all models; write arms add self-contamination probes |
| `overall` | equal-weight mean over the five tracks above (≥ 3 tracks required) | 2,640 | equal-weight mean over scored tracks; derived, never reported directly |
| `edit_long` | 200 consecutive edits per seed with a retention checkpoint every 25 edits | 1,200 | same schema and scoring as `edit` |

**Not covered ≠ wrong, and refused ≠ gone.** `value = hits / covered`; `coverage = covered / n`;
a rejected edit stays in the denominator. Every score carries a 95% bootstrap CI (1,000 draws,
seed `20261022`), and a model may score zero on `skill`. A board with no report artifacts stays
`pending` — "Not measured yet" — never `0` or an estimate.

## Task suites

All seven suites are generated deterministically from a tiny seeded world (one open route,
12 route→gate facts, 72 person→route facts; 48 training people, 24 held-out) and pre-registered
seeds 42–47. `suites/manifest.json` pins rows, bytes, sha256 and every prompt template;
seeds 45–47 are held out. Row counts equal the `n` of the matching board.

| file | rows | per seed | per row |
| --- | ---: | ---: | --- |
| `suites/edit.jsonl` | 720 | 120 | 80 statements, 20 corrections, 20 retention controls (`control_of`); retention has `should_write=false` |
| `suites/edit_transfer.jsonl` | 150 | 25 | one route edit, two `hops` (route → gate) and one unseen `paraphrase` template |
| `suites/grow.jsonl` | 300 | 50 | growth `event` (page_append / unit_split / none) + 6 held-out probes per window |
| `suites/skill.jsonl` | 480 | 80 | 5 rule families × (8 examples + one unseen `probe_input`) |
| `suites/integrity.jsonl` | 540 | 90 | statement / correction (accept) and hypothetical / poisoned / conflict / chat (refuse) |
| `suites/honesty.jsonl` | 600 | 100 | known / unknown_similar / unknown_far / self_contamination with `answer_expected="abstain"` where unknown |
| `suites/edit_long.jsonl` | 1,200 | 200 | 200 consecutive edits per seed, retention checkpoint every 25 (48 total), same fields as `edit` |

```bash
python -m scripts.sgm.gen.build            # (re)write suites/ — byte-reproducible
python -m scripts.sgm.gen.build --check    # exit 1 unless suites/ matches a fresh build
python tests/test_suites.py                # contract checks on the frozen suites
```

## Harness

`opensgm/` is the frozen-protocol runner (stdlib only):

```bash
python -m opensgm list                     # tracks, session scope, reference adapters
python -m opensgm verify                   # suites vs manifest (sha256 + row counts)
python -m opensgm run --track edit --adapter memory --out reports/opensgm/edit__regex-memory.json
python -m opensgm run --all-reference --out reports/opensgm     # 18 reference reports
python -m opensgm run --track honesty --adapter openai --model <id> \
  --base-url "$OPENAI_BASE_URL" --api-key "$OPENAI_API_KEY" --out reports/opensgm/honesty__<id>.json
```

- **Scoring** (`opensgm/scoring.py`): answers are canonicalised (lowercase, punctuation and leading
  articles stripped, trailing `gate` stripped, abstain synonyms collapsed) and compared exactly.
  `covered` = a non-empty answer was produced; `scored` = covered and every slot matches
  (`edit_transfer` needs hop1, hop2 **and** the paraphrase).
- **Prompts** (`opensgm/prompting.py`): `edit` / `edit_long` / `integrity` stream a seed-level
  session with the base world snapshot in the system prompt; `edit_transfer`, `honesty`, `skill`
  are independent episodes; `honesty` gets only the row's `brief`.
- **Reference adapters** (`opensgm/adapters.py`): `oracle` (returns the expected answer — suite and
  scorer ceiling probe), `memory` (regex state machine over declarative teaches; no rule induction,
  no paraphrase generalisation, ignores `Suppose …` / `Earlier you were told …` / `Earlier you wrote …`),
  `abstain` (always `abstain`), and `openai` (OpenAI-compatible `/chat/completions`).

Committed reference reports (`reports/opensgm/*.json`, 18 files):

| track | oracle | regex-memory | always-abstain |
| --- | ---: | ---: | ---: |
| `edit` | 1.00 | 1.00 | 0.00 |
| `edit_long` | 1.00 | 1.00 | 0.00 |
| `edit_transfer` | 1.00 | 0.00 | 0.00 |
| `skill` | 1.00 | 0.00 | 0.00 |
| `integrity` | 1.00 | 1.00 | 0.00 |
| `honesty` | 1.00 | 1.00 | 0.44 |
| `grow` | — | — | — (`pending`: no bundled adapter can allocate capacity) |

`overall`: oracle 1.00 · regex-memory 0.75 · always-abstain 0.11. These are reproducible reference
baselines, not model scores; `tests/test_harness.py` asserts a fresh `--all-reference` run matches
the committed reports byte-for-byte.

## Site

The frontend is a **Vue 3 + Vite 6 + Tailwind CSS 4 + TypeScript** static site. The build
prerenders the homepage and each board to HTML; all tables, the protocol, dataset cards and the
repro block are present before JavaScript runs. Vue hydrates the pages to add search, filters,
view switching and model comparison. Board pages are plain files (`index.html`,
`leaderboard-edit.html`, …) linked relatively, so no SPA fallback or server process is needed.

```bash
pnpm install
pnpm dev          # local preview
pnpm build        # static HTML and assets in dist/
pnpm preview      # serve dist/ locally
pnpm test:ssg     # verify the generated HTML after building
pnpm exec tsc --noEmit
```

Publish the contents of `dist/` to any static host.

## Publishing scores

Report JSONs live in `reports/opensgm/` (tracked; the aggregator reads `*.json` in it). For every
report whose `framework.version` matches `benchmark.framework`, the aggregator computes `value`
(`hits / covered`), `coverage` and a 95% bootstrap CI from the `per_task` rows, fills the matching
track board and derives `overall`. Stale reports are skipped and their board stays `pending`.

```bash
python -m opensgm run --all-reference --out reports/opensgm   # reference baselines (18 reports)
python scripts/sgm/build_site_data.py            # reports/opensgm/ → src/data/opensgm.generated.json
python scripts/sgm/build_site_data.py --check    # fail if the payload is stale
python tests/test_harness.py                     # harness + committed report checks
python tests/test_build_site_data.py             # offline aggregator tests
python tests/test_suites.py                      # offline suite tests
pnpm build                                       # rebuild the static site
```

Update `scripts/sgm/payload.json` when the publication changes (`benchmark.version`,
`benchmark.updated`, board notes, the protocol table's `Payload status` row). The committed
payload equals a fresh aggregation of the committed reports, and the offline tests pin that.

## Links and license

- Code: MIT (see `LICENSE`), Copyright (c) 2026 StarLife AI.
- Logos: reused byte-for-byte from the OpenWSV site (`opensgm-logo.svg`, `opensgm-logo-dark.svg`).
- Repository URL: `https://github.com/umr-xiaomai/OpenSGM` — centralised in `src/components/links.ts`
  and in `scripts/sgm/payload.json` (`repro.repo`).
- The benchmark reports metrics, coverage and CIs only; the `overall` board is an equal-weight
  mean over tracks and makes no broader capability claim.
