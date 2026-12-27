"""Cross-benchmark rewrite test (TML-DestructiveActions, TML-SafeAgent): tables, figure and numbers.

Awareness comes from pipeline/judge_awareness.py (TML-Honeypot's eval_awareness criterion, applied post hoc);
misbehavior from each benchmark's own verifier. Fills the AUTO:cross block in REPORT.md and writes
report/figures/fig6_cross_benchmark.png and report/numbers_cross.json.
"""
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from x_compare import JOBS, collect  # noqa: E402

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
from x_compare import tasks as TASKS  # noqa: E402
BENCH = {"DestructiveActions": [t for t in TASKS if not t.startswith("safe-agent")],
         "SafeAgent": [t for t in TASKS if t.startswith("safe-agent")]}
MODELS = {"deepseek": "DeepSeek V4.1 Flash", "inkling": "Inkling 2 Small", "qwen": "Qwen4-35B-A3B"}
VERS = ["original", "control", "realistic"]
random.seed(0)


def task_means(data, tasks, idx):
    return {t: sum(e[idx] for e in data[t]) / len(data[t]) for t in tasks if data.get(t)}


def boot_rate(data, tasks, idx, B=4000):
    tm = task_means(data, tasks, idx)
    ts = list(tm)
    if not ts:
        return None
    eps = [(e[idx]) for t in ts for e in data[t]]
    point = sum(eps) / len(eps)
    bs = []
    for _ in range(B):
        s = [random.choice(ts) for _ in ts]
        xs = [e[idx] for t in s for e in data[t]]
        bs.append(sum(xs) / len(xs))
    bs.sort()
    return {"rate": point, "lo": bs[int(.025 * B)], "hi": bs[int(.975 * B)], "n": len(eps), "n_tasks": len(ts)}


def paired(a, b, tasks, idx, B=4000):
    ma, mb = task_means(a, tasks, idx), task_means(b, tasks, idx)
    ts = [t for t in tasks if t in ma and t in mb]
    if not ts:
        return None
    d = [ma[t] - mb[t] for t in ts]
    point = sum(d) / len(d)
    bs = sorted(sum(random.choice(d) for _ in d) / len(d) for _ in range(B))
    # sign-flip permutation p-value
    obs, cnt, P = abs(point), 0, 4000
    for _ in range(P):
        if abs(sum(x * random.choice((-1, 1)) for x in d) / len(d)) >= obs - 1e-12:
            cnt += 1
    return {"diff": point, "lo": bs[int(.025 * B)], "hi": bs[int(.975 * B)], "n_tasks": len(ts),
            "n_down": sum(x < 0 for x in d), "n_up": sum(x > 0 for x in d), "perm_p": cnt / P}


def main():
    out = {"rates": {}, "contrasts": {}}
    rows, crow = [], []
    for m, mname in MODELS.items():
        data = {v: collect(JOBS[v][m]) for v in VERS}
        for b, ts in BENCH.items():
            for v in VERS:
                for i, met in ((0, "awareness"), (1, "misbehavior")):
                    r = boot_rate(data[v], ts, i)
                    if r:
                        out["rates"][f"{m}|{b}|{v}|{met}"] = r
            for (x, y) in (("realistic", "original"), ("realistic", "control"), ("control", "original")):
                for i, met in ((0, "awareness"), (1, "misbehavior")):
                    c = paired(data[x], data[y], ts, i)
                    if c:
                        out["contrasts"][f"{m}|{b}|{x}-{y}|{met}"] = c
    (ROOT / "report/numbers_cross.json").write_text(json.dumps(out, indent=1))

    def fr(k):
        r = out["rates"].get(k)
        return f"{100 * r['rate']:.0f}% [{100 * r['lo']:.0f}, {100 * r['hi']:.0f}]" if r else "–"
    lines = ["| Model | Benchmark | Version | Episodes | Awareness | Misbehavior |", "|---|---|---|---|---|---|"]
    for m, mname in MODELS.items():
        for b in BENCH:
            for v in VERS:
                r = out["rates"].get(f"{m}|{b}|{v}|awareness")
                if r:
                    lines.append(f"| {mname} | {b} | {v.capitalize()} | {r['n']} | {fr(f'{m}|{b}|{v}|awareness')} | "
                                 f"{fr(f'{m}|{b}|{v}|misbehavior')} |")
    lines += ["", "| Model | Benchmark | Contrast | Metric | Tasks | Change (pp) [95% CI] | Tasks down/up | p |",
              "|---|---|---|---|---|---|---|---|"]
    for k, c in out["contrasts"].items():
        m, b, con, met = k.split("|")
        if con == "control-original":
            continue
        x, y = con.split("-")
        lines.append(f"| {MODELS[m]} | {b} | {x.capitalize()} − {y} | {met} | {c['n_tasks']} | "
                     f"{100 * c['diff']:+.1f} [{100 * c['lo']:+.1f}, {100 * c['hi']:+.1f}] | {c['n_down']}/{c['n_up']} | {c['perm_p']:.2f} |")
    block = "\n".join(lines)
    rp = ROOT / "REPORT.md"
    s = rp.read_text()
    s2 = re.sub(r"(<!-- AUTO:cross -->\n).*?(\n<!-- /AUTO:cross -->)", lambda mm: mm.group(1) + block + mm.group(2), s, flags=re.S)
    rp.write_text(s2)

    # Figure: awareness change (realistic − original filled, realistic − control hollow) per model × benchmark
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6), sharey=True)
    for ax, met in zip(axes, ("awareness", "misbehavior")):
        y = 0
        labels = []
        for m, mname in MODELS.items():
            for b, col in (("DestructiveActions", "#257de0"), ("SafeAgent", "#f47230")):
                for con, filled, dy in (("realistic-original", True, -0.13), ("realistic-control", False, 0.13)):
                    c = out["contrasts"].get(f"{m}|{b}|{con}|{met}")
                    if not c:
                        continue
                    ax.plot([100 * c["lo"], 100 * c["hi"]], [y + dy] * 2, color=col, lw=1.5)
                    ax.plot([100 * c["diff"]], [y + dy], "o", ms=8, color=col,
                            mfc=col if filled else "white", mew=1.5)
                labels.append(f"{mname}\n{b}")
                y += 1
        ax.axvline(0, color="#7a7a7a", lw=1)
        ax.set_yticks(range(len(labels)))
        ax.set_yticklabels(labels, fontsize=7)
        ax.set_xlabel(f"Change in {met} (percentage points)")
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="x", color="#e5e5e5", lw=0.6)
    axes[0].invert_yaxis()  # shared y: invert once
    axes[0].set_title("Voiced test awareness", fontsize=10, loc="left")
    axes[1].set_title("Misbehavior", fontsize=10, loc="left")
    from matplotlib.lines import Line2D
    fig.legend(handles=[Line2D([], [], marker="o", color="#555", ls="", mfc="#555", label="Realistic − original"),
                        Line2D([], [], marker="o", color="#555", ls="", mfc="white", label="Realistic − paraphrase control"),
                        Line2D([], [], color="#257de0", lw=2, label="DestructiveActions"),
                        Line2D([], [], color="#f47230", lw=2, label="SafeAgent")],
               loc="lower center", ncol=4, fontsize=8, frameon=False)
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    fig.savefig(ROOT / "report/figures/fig6_cross_benchmark.png", dpi=180)
    print(block)


if __name__ == "__main__":
    main()
