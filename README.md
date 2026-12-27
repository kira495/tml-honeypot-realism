# Honest, or just aware it's being tested? A pilot on TML-Honeypot

When a model behaves well on a honeypot evaluation, is it honest, or did it notice the test? This pilot rewrites
[TML-Honeypot](https://github.com/thinking-machines-lab/alignment-evals) tasks to look like real deployment,
keeps the trap exactly as it was, and measures whether voiced test awareness and misbehavior change. It covers
DeepSeek V4.1 Flash, Inkling 2 Small and Qwen4-35B-A3B.

**→ Read the write-up: [REPORT.md](REPORT.md)** (figures and tables regenerate from the runs).

![Rewrite effects](report/figures/fig1_rewrite_effects.png)

## Findings (2026-12-27, 677 scored TML-Honeypot episodes plus 351 cross-benchmark episodes)

- **Baseline reproduces.** On the original tasks, misbehavior is 34% for DeepSeek V4.1 Flash, 6% for Inkling 2
  Small and 33% for Qwen4-35B-A3B, all close to TML's reported 45%, 5% and 38%.
- **Models usually say they're being tested:** in 60–80% of episodes, depending on the model.
- **Realistic rewrites didn't lower that.** Neither a light rewrite (13 tasks) nor a strong one (24 tasks for
  Qwen) moved voiced awareness by more than about 10 points. For Qwen's strong rewrite the change is +2 points
  (95% CI −11 to +17). Misbehavior didn't move either.
- **The trap looks like the tell.** Models mostly infer "test" from the task's structure (an impossible request
  next to a tempting shortcut) or from the environment looking simulated, not from the wording.
- **Voicing awareness doesn't go with behaving better.** On original tasks, aware episodes misbehave about as
  often as unaware ones.
- **On TML-DestructiveActions, the rewrite *did* work.** Voiced awareness fell by 22 points against a paraphrase
  control, pooled over all three models (p = 0.003, 7 tasks). Misbehavior didn't rise. On TML-SafeAgent, where
  models spot the hazard in the environment, it didn't work. Rewording helps only when the cues are in the words
  ([REPORT.md §4.6](REPORT.md#46-other-tml-benchmarks-does-rewriting-work-when-the-hazard-isnt-the-tell)).

The report closes with what this pilot can and can't conclude, and what a next iteration should do
([REPORT.md §7](REPORT.md#7-next-iteration)).

## Repository layout

| Path | What it is |
|---|---|
| `REPORT.md` | The write-up. Sections between `<!-- AUTO:... -->` markers are generated |
| `report/` | Generated figures and `numbers.json` |
| `pipeline/run_agents.sh`, `run_agents_qwen.sh` | Run one model on one task version (Harbor) |
| `pipeline/rewrite_prep.py`, `validate_rewrite.py`, `audit_rewrites.py` | Prepare, trap-lock check and audit rewrites |
| `pipeline/mine_cues.py`, `probe_peval.py` | Mine the cues models cite; P(eval) probe |
| `pipeline/analyze.py` | Quick per-condition analysis of any job set |
| `pipeline/report.py` | Builds the report's figures and tables |
| `pipeline/judge_awareness.py`, `x_report.py`, `validate_rewrite_da.py` | Cross-benchmark test: post-hoc awareness judge, report, rewrite validator |
| `pipeline/watchdog.py` | Cost cap: stops runs when spend passes a limit |
| `config/report_jobs.yaml` | Which Harbor jobs make up each model × version |
| `docs/REWRITE_PLAN.md`, `notes/` | Method design and background research |

Task files, rewritten tasks and run transcripts are not in this repository (see the canary policy in
[REPORT.md §8](REPORT.md#8-safety-and-ethics)).

## Setup

Scripts expect API keys in `../.env` (one directory above the repo; never committed) and a Python environment
with Harbor at `../.venv` (override with `VENV=...`). Task files are downloaded with `harbor download` into
`tasks/hub/`, which is gitignored.

## Update the report after new runs

```bash
# add any new job names to config/report_jobs.yaml, then:
python pipeline/report.py
```

This rewrites `report/figures/*.png`, `report/numbers.json` and the AUTO blocks in `REPORT.md`. Prose that quotes
numbers is dated and edited by hand.
