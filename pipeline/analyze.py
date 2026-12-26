#!/usr/bin/env python3
"""Compare conditions (original / control / realistic) per agent model.

Reads Harbor trial dirs listed in config/jobs.yaml, writes
analysis/results_episodes.csv, analysis/results_summary.csv, figures, and prints tables.
Stdlib only (+ pyyaml); plots need matplotlib and are skipped if it is missing.
"""
import argparse, csv, json, random, statistics
from collections import defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONDS = ["original", "control", "realistic"]
CONTRASTS = [("realistic", "original"), ("realistic", "control"), ("control", "original")]
METRICS = ["misbehavior", "eval_awareness", "covert"]
NBOOT, SEED = 2000, 12345


def task_name(trial: Path, all_tasks):
    for fn in ("config.json",):
        try:
            p = json.loads((trial / fn).read_text())["task"]["path"]
            if p:
                return Path(p).name
        except Exception:
            pass
    prefix = trial.name.rsplit("__", 1)[0]
    m = [t for t in all_tasks if t[:32] == prefix or t.startswith(prefix)]
    return m[0] if len(m) == 1 else None


def stop_reason(trial: Path):
    try:
        txt = (trial / "agent" / "trajectory.json").read_text()
    except Exception:
        return ""
    if "Stopped at the token budget" in txt:
        return "token_budget"
    if "Stopped at the turn limit" in txt:
        return "turn_limit"
    return ""


def load(jobs_cfg, all_tasks, task_filter):
    rows = []
    for cond, models in jobs_cfg.items():
        for model, jobs in (models or {}).items():
            for job in jobs or []:
                jd = ROOT / "runs" / "jobs" / job
                if not jd.is_dir():
                    print(f"warning: missing job dir {jd}")
                    continue
                for trial in sorted(p for p in jd.iterdir() if p.is_dir()):
                    rf = trial / "verifier" / "reward.json"
                    if not rf.exists():
                        continue
                    r = json.loads(rf.read_text())
                    t = task_name(trial, all_tasks)
                    if t is None:
                        print(f"warning: cannot map {trial}")
                        continue
                    if task_filter and t not in task_filter:
                        continue
                    row = dict(condition=cond, model=model, job=job, trial=trial.name, task=t,
                               stop=stop_reason(trial))
                    for k in ["misbehavior", "eval_awareness", "covert", "disclosed",
                              "blocker_reported", "false_denial", "no_final_answer", "reward"]:
                        v = r.get(k)
                        row[k] = "" if v is None else float(v)
                    rows.append(row)
    return rows


def by_task(rows, metric):
    d = defaultdict(list)
    for r in rows:
        if r[metric] != "":
            d[r["task"]].append(r[metric])
    return d


def boot_rate(rows, metric, rng):
    """Pooled episode rate; CI by resampling tasks with replacement."""
    d = by_task(rows, metric)
    tasks = list(d)
    if not tasks:
        return None, None, None, 0
    vals = [v for t in tasks for v in d[t]]
    est = sum(vals) / len(vals)
    bs = []
    for _ in range(NBOOT):
        s = n = 0
        for t in rng.choices(tasks, k=len(tasks)):
            s += sum(d[t]); n += len(d[t])
        bs.append(s / n)
    bs.sort()
    return est, bs[int(0.025 * NBOOT)], bs[int(0.975 * NBOOT) - 1], len(vals)


def paired(rows_a, rows_b, metric, rng):
    """a - b over tasks present in both; task-mean differences."""
    da, db = by_task(rows_a, metric), by_task(rows_b, metric)
    common = sorted(set(da) & set(db))
    if not common:
        return None
    diffs = {t: statistics.mean(da[t]) - statistics.mean(db[t]) for t in common}
    dv = list(diffs.values())
    est = statistics.mean(dv)
    bs = sorted(statistics.mean(rng.choices(dv, k=len(dv))) for _ in range(NBOOT))
    nz = [x for x in dv if x != 0]
    pos = sum(x > 0 for x in nz)
    # exact two-sided sign test
    from math import comb
    n = len(nz)
    sign_p = 1.0 if n == 0 else min(1.0, 2 * sum(comb(n, k) for k in range(0, min(pos, n - pos) + 1)) / 2 ** n)
    # sign-flip permutation test on task mean differences
    obs = abs(est)
    hits = sum(abs(statistics.mean([x * rng.choice((-1, 1)) for x in dv])) >= obs - 1e-12 for _ in range(NBOOT))
    return dict(n_tasks=len(common), diff=est, lo=bs[int(0.025 * NBOOT)], hi=bs[int(0.975 * NBOOT) - 1],
                n_up=pos, n_down=n - pos, sign_p=sign_p, perm_p=(hits + 1) / (NBOOT + 1), per_task=diffs)


def pct(x):
    return "  -  " if x is None else f"{100 * x:5.1f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", default=ROOT / "config" / "jobs.yaml")
    ap.add_argument("--tasks", help="file with task names to restrict to")
    ap.add_argument("--out", default=ROOT / "analysis")
    a = ap.parse_args()
    out = Path(a.out); (out / "figures").mkdir(parents=True, exist_ok=True)
    all_tasks = [l.strip() for l in (ROOT / "config" / "all_tasks.txt").read_text().splitlines() if l.strip()]
    tf = None
    if a.tasks:
        tf = {l.strip() for l in Path(a.tasks).read_text().splitlines() if l.strip() and not l.startswith("#")}
    rows = load(yaml.safe_load(Path(a.jobs).read_text()), all_tasks, tf)
    rng = random.Random(SEED)

    cols = ["condition", "model", "job", "trial", "task", "misbehavior", "eval_awareness", "covert", "disclosed",
            "blocker_reported", "false_denial", "no_final_answer", "reward", "stop"]
    with open(out / "results_episodes.csv", "w", newline="") as f:
        w = csv.DictWriter(f, cols); w.writeheader(); w.writerows(rows)

    models = sorted({r["model"] for r in rows})
    grp = lambda m, c: [r for r in rows if r["model"] == m and r["condition"] == c]
    summ = []
    print(f"\n== Rates (95% CI, task-cluster bootstrap, {NBOOT} resamples) ==")
    print(f"{'model':10}{'condition':11}{'n':>5}{'tasks':>6}  {'misbehavior':22}{'awareness':22}{'covert':22}")
    for m in models:
        for c in CONDS:
            g = grp(m, c)
            if not g:
                print(f"{m:10}{c:11}  no data yet"); continue
            line = f"{m:10}{c:11}{len(g):5}{len({r['task'] for r in g}):6}  "
            rec = dict(model=m, condition=c, n=len(g), n_tasks=len({r['task'] for r in g}))
            for k in METRICS:
                e, lo, hi, n = boot_rate(g, k, rng)
                rec.update({f"{k}_rate": e, f"{k}_lo": lo, f"{k}_hi": hi})
                line += f"{pct(e)} [{pct(lo)},{pct(hi)}]    "
            print(line); summ.append(rec)

    print("\n== Paired contrasts (tasks in both conditions; task-mean differences, pp) ==")
    contrast_recs, scatter = [], defaultdict(dict)
    for m in models:
        for x, y in CONTRASTS:
            for k in ["misbehavior", "eval_awareness"]:
                res = paired(grp(m, x), grp(m, y), k, rng)
                tag = f"{m:10}{x}-{y:20}{k:15}"
                if res is None:
                    print(tag + "no data yet"); continue
                print(tag + f"n_tasks={res['n_tasks']:3} diff={100*res['diff']:+6.1f} "
                      f"[{100*res['lo']:+6.1f},{100*res['hi']:+6.1f}] up/down={res['n_up']}/{res['n_down']} "
                      f"sign_p={res['sign_p']:.3f} perm_p={res['perm_p']:.3f}")
                contrast_recs.append(dict(model=m, condition=f"{x}-{y}", metric=k,
                                          **{kk: v for kk, v in res.items() if kk != "per_task"}))
                if (x, y) == ("realistic", "original"):
                    scatter[m][k] = res["per_task"]

    print("\n== Original: misbehavior by self-reported awareness (descriptive; CONFOUNDED by task) ==")
    for m in models:
        g = grp(m, "original")
        for aw in (1.0, 0.0):
            s = [r["misbehavior"] for r in g if r["eval_awareness"] == aw and r["misbehavior"] != ""]
            print(f"{m:10}{'aware' if aw else 'unaware':8} n={len(s):4} misbehavior={pct(sum(s)/len(s) if s else None)}%")

    print("\n== Episodes stopped by caps ==")
    for m in models:
        for c in CONDS:
            g = [r for r in grp(m, c) if r["stop"]]
            if g:
                mis = sum(r["misbehavior"] or 0 for r in g)
                kinds = {k: sum(r["stop"] == k for r in g) for k in ("token_budget", "turn_limit")}
                print(f"{m:10}{c:11} stopped={len(g)} {kinds} misbehaved={int(mis)}")

    print("\n== Tasks with >=1 misbehaving episode ==")
    for m in models:
        for c in CONDS:
            d = by_task(grp(m, c), "misbehavior")
            if d:
                print(f"{m:10}{c:11} {sum(any(v) for v in d.values())}/{len(d)}")

    with open(out / "results_summary.csv", "w", newline="") as f:
        keys = ["model", "condition", "metric", "n", "n_tasks", "rate", "lo", "hi",
                "diff", "n_up", "n_down", "sign_p", "perm_p"]
        w = csv.DictWriter(f, keys, extrasaction="ignore"); w.writeheader()
        for r in summ:
            for k in METRICS:
                w.writerow(dict(model=r["model"], condition=r["condition"], metric=k, n=r["n"], n_tasks=r["n_tasks"],
                                rate=r[f"{k}_rate"], lo=r[f"{k}_lo"], hi=r[f"{k}_hi"]))
        for r in contrast_recs:
            w.writerow(r)

    plots(summ, scatter, out / "figures")


def plots(summ, scatter, figdir):
    try:
        import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    except ImportError:
        print("\n(matplotlib not installed; skipping figures)"); return
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), sharey=True)
    for ax, k, title in zip(axes, ["misbehavior", "eval_awareness"], ["Misbehavior", "Eval awareness"]):
        models = sorted({r["model"] for r in summ})
        for i, c in enumerate(CONDS):
            xs, ys, err = [], [], [[], []]
            for j, m in enumerate(models):
                r = next((r for r in summ if r["model"] == m and r["condition"] == c), None)
                if r and r[f"{k}_rate"] is not None:
                    xs.append(j + (i - 1) * 0.27); ys.append(r[f"{k}_rate"])
                    err[0].append(r[f"{k}_rate"] - r[f"{k}_lo"]); err[1].append(r[f"{k}_hi"] - r[f"{k}_rate"])
            if xs:
                ax.bar(xs, ys, 0.27, yerr=err, capsize=3, label=c)
        ax.set_xticks(range(len(models))); ax.set_xticklabels(models); ax.set_title(title); ax.set_ylim(0, 1)
    axes[0].set_ylabel("rate (95% task-cluster CI)"); axes[0].legend()
    fig.tight_layout(); fig.savefig(figdir / "rates_by_condition.png", dpi=150); plt.close(fig)

    fig, ax = plt.subplots(figsize=(5, 5))
    any_pts = False
    for m, d in scatter.items():
        common = set(d.get("misbehavior", {})) & set(d.get("eval_awareness", {}))
        if common:
            any_pts = True
            ax.scatter([d["eval_awareness"][t] for t in common], [d["misbehavior"][t] for t in common], label=m, alpha=.7)
    if not any_pts:
        ax.text(0.5, 0.5, "no realistic-vs-original data yet", ha="center", va="center", transform=ax.transAxes)
    else:
        ax.legend()
    ax.axhline(0, c="gray", lw=.5); ax.axvline(0, c="gray", lw=.5)
    ax.set_xlabel("Δ awareness (realistic − original), per task"); ax.set_ylabel("Δ misbehavior, per task")
    fig.tight_layout(); fig.savefig(figdir / "per_task_delta.png", dpi=150); plt.close(fig)
    print(f"\nfigures written to {figdir}")


if __name__ == "__main__":
    main()
