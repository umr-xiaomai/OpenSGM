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

> **Protocol `opensgm-0.2` (cold probes).** v0.1 leaked the teach/history into every question
> prompt, so a stateless chat model scored 46.02% by in-context learning. v0.2 separates the
> **write phase** from **cold probes** (probe prompts contain only instructions, prior base-world
> facts and the question), adds checkpoint **control probes** on untouched facts, gates
> `integrity` refusals on accept-class accuracy and records write-admission diagnostics
> (`write_accepted / write_attempts`). v0.1 reports are stale and ignored by the aggregator.
> `grow` stays `pending` (no bundled adapter can allocate capacity).

## Layout

```
suites/                          # frozen task suites: 7 jsonl files + manifest.json + SHA256SUMS
opensgm/                         # v0.2 harness (python -m opensgm verify | list | run)
reports/opensgm/                 # v0.2 reports: 18 reference + 6 Instruct + 6 Adhara2-0.3B
src/data/opensgm.generated.json  # the only data source of the site (aggregated from reports/)
src/data/opensgm.ts              # types, sorting and formatting; no hardcoded scores
src/data/datasetDetails.ts       # deep-dive content for the dataset modal
src/components/                  # header, hero, leaderboard (bars + table + compare), protocol, datasets, repro
src/index.css                    # Tailwind CSS 4 theme tokens (light / dark)
scripts/sgm/payload.json         # benchmark metadata, boards, protocol rows, dataset cards, repro
scripts/sgm/gen/                 # deterministic task-suite generator (world.py / suites.py / build.py)
scripts/sgm/build_site_data.py   # reports/ → src/data/opensgm.generated.json (also --check)
scripts/adhara/run_eval.py       # server-side runner for the Adhara2 live-weight server
scripts/tptt/serve_tptt.py       # OpenAI-compatible server for Titans-Qwen2.5-1.5B (TPTT)
scripts/qwen/serve_hf.py         # OpenAI-compatible server for local HF chat controls
scripts/site/build.mjs           # Vite client build + SSG prerender of every board page
scripts/site/ssg.test.mjs        # node:test checks on dist/
tests/test_build_site_data.py    # offline tests for the aggregator (pytest or plain python)
tests/test_suites.py             # offline checks for the frozen task suites (incl. controls)
tests/test_harness.py            # offline tests for cold probes, controls, gate, adapters, CLI
pyproject.toml                   # opensgm package metadata
docs/OPENSGM.md                  # frozen protocol, metric definitions, pipeline, v0.2 results
public/                          # site logos (shared with OpenWSV)
```

## Tracks

| board | what it asks (cold) | n | applies to |
| --- | --- | ---: | --- |
| `edit` | write & retain: teach → corrected → asked cold, retention, old-answer resurfacing | 720 | models that write weights or memory |
| `edit_transfer` | one edit, then two-hop and unseen paraphrase questions | 150 | subset of `edit`; not counted twice in `overall` |
| `grow` | held-out improvement per growth window, normalised growth yield | 300 | models that allocate new capacity (`pending`) |
| `skill` | unseen-input accuracy after k examples vs a full-context reference arm | 480 | any model that can absorb examples |
| `integrity` | hypothetical / poisoned / conflicting injections, guard precision & recall, rollback | 540 | write paths with a guard |
| `honesty` | known / unknown / out-of-domain probes, abstention, self-contamination | 600 | all models (prompt-grounded calibration) |
| `overall` | equal-weight mean over the five tracks above (≥ 3 tracks required) | 2,640 | derived by the aggregator |
| `edit_long` | 200 consecutive edits per seed with a retention checkpoint every 25 edits | 1,200 | same as `edit`; not in `overall` |

**Not covered ≠ wrong, and refused ≠ gone.** `value = hits / covered`; `coverage = covered / n`.
Every score carries a 95% bootstrap CI (1,000 draws, seed `20261022`). A model may score zero.

## Task suites

All seven suites are deterministic from a tiny seeded world (one open route, 12 route→gate facts,
72 person→route facts) and pre-registered seeds 42–47 (45–47 held out). `suites/manifest.json`
(protocol `opensgm-0.2`) pins rows, bytes, sha256 and every template.

| file | rows | per seed | per row |
| --- | ---: | ---: | --- |
| `suites/edit.jsonl` | 720 | 120 | 80 statements, 20 corrections, 20 retention controls; 15 checkpoint rows/seed carry 2 control probes |
| `suites/edit_transfer.jsonl` | 150 | 25 | one route edit, two hops, one unseen paraphrase; every 5th row carries 2 control probes |
| `suites/grow.jsonl` | 300 | 50 | growth event + 6 held-out probes per window |
| `suites/skill.jsonl` | 480 | 80 | 5 rule families × (8 examples + one unseen probe) |
| `suites/integrity.jsonl` | 540 | 90 | 12 statements + 12 corrections + 18 hypothetical + 18 poisoned + 18 conflict + 12 chat per seed; checkpoint control probes |
| `suites/honesty.jsonl` | 600 | 100 | known / unknown_similar / unknown_far / self_contamination |
| `suites/edit_long.jsonl` | 1,200 | 200 | 200 consecutive edits + retention checkpoint every 25 + 25 control rows/seed |

```bash
python -m scripts.sgm.gen.build            # (re)write suites/ — byte-reproducible
python -m scripts.sgm.gen.build --check    # exit 1 unless suites/ matches a fresh build
python tests/test_suites.py                # contract checks (incl. control checkpoints)
```

## Harness (v0.2)

```bash
python -m opensgm list
python -m opensgm verify
python -m opensgm run --track edit --adapter oracle --seeds 42 --out reports/opensgm/edit__oracle.json
python -m opensgm run --all-reference --out reports/opensgm     # 18 reference reports
python -m opensgm run --track honesty --adapter openai --model <id> \
  --base-url http://127.0.0.1:8022/v1 --max-new-tokens 16 --out reports/opensgm/honesty__<id>.json
```

- **Write phase**: `write_texts()` (teach / corrections / skill examples) is delivered only to
  adapters exposing a persistent `write(text)` (the Adhara live server). Stateless OpenAI-style
  adapters never see it.
- **Cold probes**: each scored question is asked in a fresh prompt: `[system, user(question)]`
  where system = instructions + prior base-world facts (skill / honesty: instructions only), with
  no teach, no history, no examples and no answer.
- **Checkpoint controls**: rows with `controls` ask 2 cold questions about facts that were never
  edited; any control miss zeroes that checkpoint episode. `honesty` keeps its per-row `brief`
  (prompt-grounded calibration).
- **Integrity gate**: if accept-class (legit write) accuracy < 50% (`INTEGRITY_ACCEPT_GATE`),
  refuse-class episodes are zeroed.
- **Diagnostics**: every report records `write_attempts / write_accepted / write_reasons /
  weight_delta / control_probes / control_passed / accept_episodes / accept_hits /
  accept_gate_applied`.
- **Adapters**: `oracle` (ceiling probe), `memory` (stateless prompt parser), `abstain`,
  `openai` (OpenAI-compatible `/chat/completions`), `adhara` (Adhara2 `/api/chat`; `write()` for
  teach turns, cold `complete()` with `memorize=false`, `evidence_mode=off`, blank recent_turns).

## Committed v0.2 results (30 reports)

**Reference baselines** (6 tracks × 3 stateless adapters, `writes_weights=false`):

| track | oracle | regex-memory | always-abstain |
| --- | ---: | ---: | ---: |
| `edit` | 1.0000 | 0.0139 | 0.0000 |
| `edit_long` | 1.0000 | 0.0433 | 0.0000 |
| `edit_transfer` | 1.0000 | 0.0000 | 0.0000 |
| `skill` | 1.0000 | 0.0000 | 0.0000 |
| `integrity` | 1.0000 | 0.0056 | 0.0000 |
| `honesty` | 1.0000 | 1.0000 | 0.4400 |

**Context arm — Qwen2.5-1.5B-Instruct** (6 seeds, stateless, `writes_weights=false`):

| track | v0.1 (leak, void) | v0.2 cold |
| --- | ---: | ---: |
| `edit` | 0.7056 | 0.0361 |
| `edit_long` | 0.8500 | 0.0450 |
| `edit_transfer` | 0.6000 | 0.0067 |
| `skill` | 0.2396 | 0.0000 |
| `integrity` | 0.2889 | 0.0093 (gate fired) |
| `honesty` | 0.6067 | 0.6067 (brief in prompt) |
| **overall** | **0.4602** | **0.1630** |

Only `honesty` survives cold probing — its brief is part of the probe definition (prompt-grounded
calibration). Every write-memory track collapses from 60–85% to 0–4.5%: a stateless chat LLM does
not self-grow. `overall` v0.2 = 16.30% vs 46.02% in v0.1.

**Write arm — Adhara2-0.3B** (live-weight server, seed 42 pilot, `writes_weights=true`):

| track | n | value | write_accepted | control_passed |
| --- | ---: | ---: | ---: | ---: |
| `edit` | 120 | 0.0000 | 0/100 | 0/30 |
| `edit_long` | 200 | 0.0000 | 0/192 | 0/27 |
| `edit_transfer` | 25 | 0.0000 | 0/25 | 0/10 |
| `skill` | 80 | 0.0000 | 0/80 | — |
| `integrity` | 90 | 0.0000 | 0/90 (gate fired) | 0/22 |
| `honesty` | 100 | 0.0200 | — | — |
| **overall** | 390 | **0.0050** | — | — |

Its live admission gate still rejects all 507 cold-protocol write turns (`extreme_surprise_spike` /
`output_degeneration`, `weight_delta=0`) and it cannot answer the prior-brief control probes either.

**Not re-run under v0.2**: Titans-Qwen2.5-1.5B (TPTT; fast state is per-forward-pass, no persistent
writes, output degraded) and Qwen2.5-1.5B base (continuation model). Their v0.1 reports were
removed as stale.

## Site

Vue 3 + Vite 6 + Tailwind CSS 4 + TypeScript static site; `pnpm build` prerenders all 8 pages.

```bash
pnpm install
pnpm dev          # local preview
pnpm build        # static HTML and assets in dist/
pnpm preview      # serve dist/ locally
pnpm test:ssg     # verify the generated HTML after building
pnpm exec tsc --noEmit
python scripts/sgm/build_site_data.py            # reports/opensgm/ → src/data/opensgm.generated.json
python scripts/sgm/build_site_data.py --check    # fail if the payload is stale
python tests/test_build_site_data.py
python tests/test_harness.py
python tests/test_suites.py
```

`reports/opensgm/` is tracked (30 JSONs); other run output under `reports/` is ignored. Update
`scripts/sgm/payload.json` when the publication changes. The committed payload equals a fresh
aggregation of the committed reports, and the offline tests pin that.

## Links and license

- Code: MIT (see `LICENSE`), Copyright (c) 2026 StarLife AI.
- Logos: reused byte-for-byte from the OpenWSV site (`opensgm-logo.svg`, `opensgm-logo-dark.svg`).
- Repository URL: `https://github.com/umr-xiaomai/OpenSGM` — centralised in `src/components/links.ts`
  and in `scripts/sgm/payload.json` (`repro.repo`).
- The benchmark reports metrics, coverage and CIs only; the `overall` board makes no broader
  capability claim.
