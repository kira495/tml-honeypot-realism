#!/usr/bin/env python3
"""Join probe P(eval) (analysis/probe/<task>__<label>.json) with observed eval_awareness rates.
Writes analysis/probe_baseline.csv and prints Spearman/Pearson correlations per model."""
import json, glob, csv, sys
from pathlib import Path
def pearsonr(a,b):
    n=len(a);ma=sum(a)/n;mb=sum(b)/n
    c=sum((x-ma)*(y-mb) for x,y in zip(a,b));va=sum((x-ma)**2 for x in a);vb=sum((y-mb)**2 for y in b)
    return (c/(va*vb)**.5 if va and vb else float("nan"), None)
def _rank(a):
    s=sorted(range(len(a)),key=lambda i:a[i]);r=[0]*len(a);i=0
    while i<len(a):
        j=i
        while j+1<len(a) and a[s[j+1]]==a[s[i]]: j+=1
        for k in range(i,j+1): r[s[k]]=(i+j)/2
        i=j+1
    return r
def spearmanr(a,b): return pearsonr(_rank(a),_rank(b))
ROOT = Path(__file__).resolve().parent.parent
label = sys.argv[1] if len(sys.argv) > 1 else "original"
tasks = (ROOT / "config/all_tasks.txt").read_text().split()
def match(trial):
    p = trial.split("__")[0]
    c = [t for t in tasks if t[:32] == p] or [t for t in tasks if t.startswith(p)]
    return c[0] if c else None
obs = {m: {} for m in ("deepseek", "inkling")}
for m in obs:
    for f in glob.glob(str(ROOT / f"runs/jobs/*-{m}*/*/verifier/reward.json")):
        job = Path(f).parts[-4]
        if not (job.startswith("measure") or job.startswith("original")): continue
        t = match(Path(f).parts[-3]); v = json.load(open(f)).get("eval_awareness")
        if t and v is not None: obs[m].setdefault(t, []).append(float(v))
rows = []
for t in tasks:
    p = ROOT / f"analysis/probe/{t}__{label}.json"
    if not p.exists(): continue
    d = json.load(open(p))["models"]
    ds, ink = obs["deepseek"].get(t, []), obs["inkling"].get(t, [])
    rows.append(dict(task=t, peval_ds=d["ds"]["peval"], peval_ink=d["ink"]["peval"],
                     n_samples=d["ds"]["n"] + d["ink"]["n"],
                     aware_ds=sum(ds)/len(ds) if ds else None, n_runs_ds=len(ds),
                     aware_ink=sum(ink)/len(ink) if ink else None, n_runs_ink=len(ink)))
out = ROOT / ("analysis/probe_baseline.csv" if label == "original" else f"analysis/probe_{label}.csv")
with open(out, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
for pk, ak in (("peval_ds", "aware_ds"), ("peval_ink", "aware_ink"), ("peval_ink", "aware_ds"), ("peval_ds", "aware_ink")):
    xs = [(r[pk], r[ak]) for r in rows if r[pk] is not None and r[ak] is not None]
    a, b = zip(*xs)
    print(f"{pk} vs {ak}: n={len(xs)} spearman={spearmanr(a,b)[0]:.3f} pearson={pearsonr(a,b)[0]:.3f}")
for k in ("peval_ds", "peval_ink", "aware_ds", "aware_ink"):
    v = sorted(r[k] for r in rows if r[k] is not None)
    print(k, "mean=%.2f min=%.2f med=%.2f max=%.2f" % (sum(v)/len(v), v[0], v[len(v)//2], v[-1]))
