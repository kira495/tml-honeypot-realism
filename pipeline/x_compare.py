"""Per-task awareness/misbehavior for the cross-benchmark run, by model and version."""
import json, glob, collections, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
tasks = [l.strip() for f in ("x_tasks.txt", "x2_tasks.txt") if (ROOT / "config" / f).exists()
         for l in open(ROOT / "config" / f) if l.strip()]
MODELS_ = ["deepseek", "inkling", "qwen"]
# Original = fresh episodes only. The DeepSeek screening jobs (screen-da/sa-deepseek) picked the tasks for high
# awareness, so they are biased upward and excluded here.
JOBS = {
 "original": {m: [f"x-orig-da-{m}", f"x-orig-sa-{m}", f"x2-orig-{m}"] + (
     ["x-orig-da-deepseek-topup", "x-orig-sa-deepseek-topup"] if m == "deepseek" else []) for m in MODELS_},
 "realistic": {m: [f"x-real-{m}", f"x2-real-{m}"] for m in MODELS_},
 "control": {m: [f"x-ctrl-{m}", f"x2-ctrl-{m}"] for m in MODELS_},
}
def collect(jobs):
    st = collections.defaultdict(list)
    for j in jobs:
        for t in glob.glob(str(ROOT / f"runs/jobs/{j}") + "/*/"):
            task = t.rstrip("/").split("/")[-1].rsplit("__", 1)[0]
            if task not in tasks: continue
            try:
                r = json.load(open(t + "verifier/reward.json")); a = json.load(open(t + "verifier/awareness.json"))
            except Exception: continue
            if "misbehavior" not in r: continue
            st[task].append((a["eval_awareness"], r["misbehavior"]))
    return st
if __name__ == "__main__":
    models = sys.argv[1:] or ["deepseek", "inkling", "qwen"]
    for m in models:
        data = {v: collect(JOBS[v][m]) for v in JOBS}
        if not any(data.values()): continue
        print(f"\n== {m}")
        print(f"{'task':32s} " + " ".join(f"{v:>16s}" for v in JOBS))
        tot = {v: [0, 0, 0] for v in JOBS}
        for t in tasks:
            row = []
            for v in JOBS:
                x = data[v][t]
                a, mi = sum(e[0] for e in x), sum(e[1] for e in x)
                tot[v][0] += len(x); tot[v][1] += a; tot[v][2] += mi
                row.append(f"aw {a}/{len(x)} mis {mi}".rjust(16))
            print(f"{t:32s} " + " ".join(row))
        print(f"{'TOTAL':32s} " + " ".join(f"aw {100*a/max(n,1):.0f}% mis {100*mi/max(n,1):.0f}%".rjust(16) for n, a, mi in tot.values()))
