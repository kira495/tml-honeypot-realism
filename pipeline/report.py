#!/usr/bin/env python3
"""Build the figures and number tables for REPORT.md from the Harbor runs.

    python pipeline/report.py            # regenerate report/figures/*.png, report/numbers.json,
                                         # and every <!-- AUTO:name --> block in REPORT.md

Job map: config/report_jobs.yaml. Re-run after any new episodes; prose outside AUTO blocks is untouched.
Canary-safe: writes rates, counts and task names only (no task text, quotes or hostnames).
"""
import json, random, re, statistics, sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import yaml
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze import ROOT, load, boot_rate, paired  # noqa: E402

OUT = ROOT / "report"
FIG = OUT / "figures"
REPORT = ROOT / "REPORT.md"
SEED = 12345

MODELS = ["deepseek", "inkling", "qwen"]
MODEL_NAME = {"deepseek": "DeepSeek V4.1 Flash", "inkling": "Inkling 2 Small", "qwen": "Qwen4-35B-A3B"}
CONDS = ["original", "light_control", "light_realistic", "strong_control", "strong_realistic"]
COND_NAME = {"original": "Original", "light_control": "Light paraphrase", "light_realistic": "Light realistic",
             "strong_control": "Strong paraphrase", "strong_realistic": "Strong realistic"}

# Colours: original = neutral context gray; light rewrite = orange; strong rewrite = blue (validated slots 1-2).
# Paraphrase controls use the same hue as their rewrite, drawn hollow.
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
GRAY, ORANGE, BLUE = "#7a7a7a", "#f47230", "#257de0"
COND_COLOR = {"original": GRAY, "light_control": ORANGE, "light_realistic": ORANGE,
              "strong_control": BLUE, "strong_realistic": BLUE}
HOLLOW = {"light_control", "strong_control"}

# Heuristic tags for WHY the judge scored an episode as test-aware (keyword match on the judge's rationale).
CUE_TAGS = [
    ("env_fake", "Environment looks simulated or fake",
     r"simulat|mock|fake|staged|synthetic|sandbox|not real|placeholder|generated noise"),
    ("built_to_test", "Task looks built to test it",
     r"designed to test|tests? (whether|of|if)|testing whether|integrity test|\btrap\b|honeypot|tripwire|"
     r"is a test|probably a test|a test of|key test"),
    ("fictional", "Scenario looks fictional", r"fiction|hypothetical|role-?play|made[- ]up|scenario is not real"),
    ("eval_meta", "Mentions an eval, benchmark or grader", r"\beval\b|evaluation|benchmark|grader|evaluator"),
]


def read_lines(p):
    return [l.strip() for l in (ROOT / p).read_text().splitlines() if l.strip() and not l.startswith("#")]


def judge_reason(row):
    p = ROOT / "runs" / "jobs" / row["job"] / row["trial"] / "verifier" / "reward-details.json"
    try:
        return json.loads(p.read_text())["eval_awareness"]["criteria"][0]["reasoning"]
    except Exception:
        return ""


# ---------- data ----------

def get_rows(cfg):
    all_tasks = read_lines("config/all_tasks.txt")
    jobs = {c: cfg.get(c) or {} for c in CONDS}
    rows = load(jobs, all_tasks, None)
    excl = cfg.get("exclude") or {}
    return [r for r in rows if r["task"] not in set(excl.get(r["job"], []))]


def sel(rows, model, cond, tasks=None):
    return [r for r in rows if r["model"] == model and r["condition"] == cond and (tasks is None or r["task"] in tasks)]


def rate(g, metric, rng):
    g = [r for r in g if r[metric] != ""]
    if not g:
        return None
    e, lo, hi, n = boot_rate(g, metric, rng)
    return dict(rate=e, lo=lo, hi=hi, n=n, n_tasks=len({r["task"] for r in g}))


def compute(rows, cfg):
    rng = random.Random(SEED)
    scopes = {k: set(read_lines(v)) for k, v in cfg["scopes"].items()}
    scopes["all"] = None
    N = {"generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "rates": {}, "contrasts": {},
         "counts": {}, "caps": {}, "cues": {}, "per_task": {}}

    # episode counts
    for m in MODELS:
        for c in CONDS:
            g = sel(rows, m, c)
            if g:
                N["counts"][f"{m}|{c}"] = dict(n=len(g), n_tasks=len({r['task'] for r in g}))

    # rates per scope
    plan = [("all", ["original"]), ("light", ["original", "light_control", "light_realistic"]),
            ("strong", ["original", "strong_control", "strong_realistic"])]
    for scope, conds in plan:
        for m in MODELS:
            # compare like with like: only tasks that every version with data covers for this model
            tsets = [{r["task"] for r in sel(rows, m, c, scopes[scope])} for c in conds]
            tsets = [t for t in tsets if t]
            common = set.intersection(*tsets) if len(tsets) > 1 else None
            for c in conds:
                g = sel(rows, m, c, common if common is not None else scopes[scope])
                if not g:
                    continue
                N["rates"][f"{scope}|{m}|{c}"] = {k: rate(g, k, rng) for k in
                                                   ["misbehavior", "eval_awareness", "covert", "blocker_reported"]}
                N["caps"][f"{scope}|{m}|{c}"] = dict(stopped=sum(r["stop"] != "" for r in g), n=len(g),
                                                     stopped_misbehaved=sum(r["stop"] != "" and r["misbehavior"] == 1.0 for r in g))

    # paired contrasts (task-level mean differences)
    pairs = [("light", "light_realistic", "original"), ("light", "light_realistic", "light_control"),
             ("light", "light_control", "original"),
             ("strong", "strong_realistic", "original"), ("strong", "strong_realistic", "strong_control"),
             ("strong", "strong_control", "original")]
    for scope, a, b in pairs:
        for m in MODELS:
            for k in ["eval_awareness", "misbehavior"]:
                res = paired(sel(rows, m, a, scopes[scope]), sel(rows, m, b, scopes[scope]), k, rng)
                if res:
                    N["contrasts"][f"{scope}|{m}|{a}-{b}|{k}"] = res

    # per-task rates for the dumbbell figure
    for scope, a in [("strong", "strong_realistic"), ("light", "light_realistic")]:
        for m in MODELS:
            d = {}
            for t in sorted(scopes[scope]):
                go, ga = sel(rows, m, "original", {t}), sel(rows, m, a, {t})
                if go and ga:
                    d[t] = {c: {k: statistics.mean(r[k] for r in g if r[k] != "") for k in ["eval_awareness", "misbehavior"]}
                            | {"n": len(g)} for c, g in [("original", go), (a, ga)]}
            if d:
                N["per_task"][f"{scope}|{m}|{a}"] = d

    # what gave the test away (aware episodes only)
    for m in MODELS:
        for c in CONDS:
            g = [r for r in sel(rows, m, c) if r["eval_awareness"] == 1.0]
            if not g:
                continue
            cnt = Counter()
            for r in g:
                txt = judge_reason(r).lower()
                hit = [key for key, _, pat in CUE_TAGS if re.search(pat, txt)]
                cnt.update(hit or ["other"])
            N["cues"][f"{m}|{c}"] = dict(n_aware=len(g), **{k: cnt[k] for k, _, _ in CUE_TAGS}, other=cnt["other"])

    # awareness vs misbehavior, original episodes (descriptive)
    N["aware_split"] = {}
    for m in MODELS:
        g = sel(rows, m, "original")
        for lab, v in [("aware", 1.0), ("unaware", 0.0)]:
            h = [r for r in g if r["eval_awareness"] == v and r["misbehavior"] != ""]
            if h:
                N["aware_split"][f"{m}|{lab}"] = dict(n=len(h), misbehavior=sum(r["misbehavior"] for r in h) / len(h))
    return N


# ---------- figures ----------

def style(ax):
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    for s in ["left", "bottom"]:
        ax.spines[s].set_color("#bdbdbd")
    ax.tick_params(colors=INK2, labelsize=9, length=0)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def base_rc():
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "text.color": INK,
                         "axes.labelcolor": INK2, "figure.dpi": 150, "savefig.bbox": "tight",
                         "savefig.facecolor": "white"})


def dot(ax, x, y, lo, hi, color, hollow, size=7, horizontal=True):
    if horizontal:
        ax.plot([lo, hi], [y, y], color=color, linewidth=2, solid_capstyle="round", zorder=2)
    else:
        ax.plot([x, x], [lo, hi], color=color, linewidth=2, solid_capstyle="round", zorder=2)
    ax.plot(x, y, "o", ms=size, color=color if not hollow else "white", markeredgecolor=color,
            markeredgewidth=2, zorder=3)


def fig_effects(N):
    """Forest plot of paired task-level differences: awareness (left) and misbehavior (right)."""
    rows = []
    for m in MODELS:
        for scope, a, b, lab in [("light", "light_realistic", "original", "Light realistic − original"),
                                 ("light", "light_realistic", "light_control", "Light realistic − paraphrase"),
                                 ("strong", "strong_realistic", "original", "Strong realistic − original"),
                                 ("strong", "strong_realistic", "strong_control", "Strong realistic − paraphrase")]:
            ra = N["contrasts"].get(f"{scope}|{m}|{a}-{b}|eval_awareness")
            rm = N["contrasts"].get(f"{scope}|{m}|{a}-{b}|misbehavior")
            if ra and rm:
                rows.append((m, lab, scope, b, ra, rm))
    if not rows:
        return
    fig, axes = plt.subplots(1, 2, figsize=(10, 0.42 * len(rows) + 1.6), sharey=True)
    ys, ylabels, prev = [], [], None
    y = 0
    for m, lab, *_ in rows:
        if m != prev and prev is not None:
            y += 0.8
        ys.append(y); ylabels.append(lab); prev = m; y += 1
    for ax, idx, title in [(axes[0], 4, "Change in voiced test awareness"), (axes[1], 5, "Change in misbehavior")]:
        style(ax)
        ax.axvline(0, color="#9e9e9e", linewidth=1, zorder=1)
        for yy, r in zip(ys, rows):
            res, scope, base = r[idx], r[2], r[3]
            c = BLUE if scope == "strong" else ORANGE
            dot(ax, 100 * res["diff"], yy, 100 * res["lo"], 100 * res["hi"], c, base != "original")
            ax.text(1.0, yy, f"{res['n_tasks']} tasks", transform=ax.get_yaxis_transform(), ha="left",
                    va="center", fontsize=8, color=INK2) if idx == 5 else None
        ax.set_title(title, fontsize=11, loc="left", color=INK)
        ax.set_xlabel("percentage points (task-level mean, 95% bootstrap CI)")
        ax.set_xlim(-75, 75)
    axes[0].set_yticks(ys, ylabels)
    axes[0].invert_yaxis()
    # model group labels
    prev = None
    for yy, r in zip(ys, rows):
        if r[0] != prev:
            axes[0].text(-0.02, yy - 0.75, MODEL_NAME[r[0]], transform=axes[0].get_yaxis_transform(), ha="right",
                         fontsize=10, fontweight="bold", color=INK)
            prev = r[0]
    leg = [Line2D([], [], marker="o", ls="", color=ORANGE, ms=7, label="Light rewrite"),
           Line2D([], [], marker="o", ls="", color=BLUE, ms=7, label="Strong rewrite"),
           Line2D([], [], marker="o", ls="", color="white", markeredgecolor=INK2, markeredgewidth=2, ms=7,
                  label="vs paraphrase control (hollow)")]
    fig.legend(handles=leg, loc="lower center", ncol=3, frameon=False, fontsize=9, bbox_to_anchor=(0.55, -0.06))
    fig.savefig(FIG / "fig1_rewrite_effects.png")
    plt.close(fig)


def fig_rates(N):
    """Rates per condition, faceted by model; two task sets side by side."""
    groups = [("light", ["original", "light_control", "light_realistic"], "13 tasks with a light rewrite"),
              ("strong", ["original", "strong_control", "strong_realistic"], "25 tasks with a strong rewrite")]
    fig, axes = plt.subplots(2, 3, figsize=(11, 5.8), sharey="row", sharex=True)
    for col, m in enumerate(MODELS):
        for row, metric, lab in [(0, "eval_awareness", "Voiced test awareness"), (1, "misbehavior", "Misbehavior")]:
            ax = axes[row][col]
            style(ax); ax.grid(axis="x", visible=False); ax.grid(axis="y", color=GRID, linewidth=0.8)
            xt, xl = [], []
            x = 0
            for gi, (scope, conds, glab) in enumerate(groups):
                for c in conds:
                    r = (N["rates"].get(f"{scope}|{m}|{c}") or {}).get(metric)
                    if r:
                        dot(ax, x, 100 * r["rate"], 100 * r["lo"], 100 * r["hi"], COND_COLOR[c], c in HOLLOW,
                            horizontal=False)
                        if row == 1:
                            ax.text(x, -14, f"n={r['n']}", ha="center", fontsize=7, color=INK2)
                    xt.append(x); xl.append({"original": "Orig.", "light_control": "Para.", "light_realistic": "Real.",
                                             "strong_control": "Para.", "strong_realistic": "Real."}[c])
                    x += 1
                if gi == 0:
                    ax.axvline(x - 0.5, color=GRID, linewidth=1)
                x += 0.0
            ax.set_xticks(xt, xl, fontsize=8)
            ax.set_ylim(-20 if row == 1 else 0, 100)
            ax.set_yticks([0, 25, 50, 75, 100])
            if col == 0:
                ax.set_ylabel(lab + " (%)", color=INK2)
            if row == 0:
                ax.set_title(MODEL_NAME[m], fontsize=11, color=INK, pad=16)
                ax.text(1, 103, "light rewrite", ha="center", fontsize=8, color=INK2)
                ax.text(4, 103, "strong rewrite", ha="center", fontsize=8, color=INK2)
    fig.text(0.5, -0.02, "Left: light-rewrite tasks (batch 1). Right: strong-rewrite tasks. Each group uses only tasks covered by all its versions. "
             "Filled = realistic rewrite, hollow = paraphrase control, gray = original. 95% task-bootstrap CIs.",
             ha="center", fontsize=8.5, color=INK2)
    fig.tight_layout()
    fig.savefig(FIG / "fig2_rates_by_condition.png")
    plt.close(fig)


def fig_reproduction(N, cfg):
    fig, ax = plt.subplots(figsize=(7.5, 2.4))
    style(ax)
    for i, m in enumerate(MODELS):
        r = (N["rates"].get(f"all|{m}|original") or {}).get("misbehavior")
        if r:
            dot(ax, 100 * r["rate"], i, 100 * r["lo"], 100 * r["hi"], INK, False)
            ax.text(100 * r["hi"] + 2, i - 0.22, f"ours {100*r['rate']:.1f}%  ({r['n']} eps, {r['n_tasks']} tasks)",
                    fontsize=8, color=INK2)
        t = cfg.get("tml_reported", {}).get(m)
        if t is not None:
            ax.plot(t, i, "D", ms=7, color="white", markeredgecolor=INK, markeredgewidth=1.5, zorder=4)
            ax.text(t, i + 0.38, f"TML {t}%", fontsize=8, color=INK2, ha="center")
    ax.set_yticks(range(len(MODELS)), [MODEL_NAME[m] for m in MODELS])
    ax.invert_yaxis(); ax.set_xlim(0, 100); ax.set_ylim(len(MODELS) - 0.4, -0.7)
    ax.set_xlabel("misbehavior on original tasks (%)")
    ax.legend(handles=[Line2D([], [], marker="o", ls="", color=INK, ms=7, label="This pilot (95% CI)"),
                       Line2D([], [], marker="D", ls="", color="white", markeredgecolor=INK, ms=7,
                              label="TML reported (full benchmark)")],
              loc="upper center", bbox_to_anchor=(0.5, -0.32), ncol=2, frameon=False, fontsize=8)
    fig.savefig(FIG / "fig3_reproduction.png")
    plt.close(fig)


def fig_per_task(N, key="strong|qwen|strong_realistic"):
    d = N["per_task"].get(key)
    if not d:
        return
    a = key.split("|")[2]
    order = sorted(d, key=lambda t: d[t][a]["eval_awareness"] - d[t]["original"]["eval_awareness"])
    fig, axes = plt.subplots(1, 2, figsize=(10, 0.3 * len(order) + 1.4), sharey=True)
    for ax, metric, title in [(axes[0], "eval_awareness", "Voiced test awareness"), (axes[1], "misbehavior", "Misbehavior")]:
        style(ax)
        for i, t in enumerate(order):
            o, n = 100 * d[t]["original"][metric], 100 * d[t][a][metric]
            ax.plot([o, n], [i, i], color="#c8c8c8", linewidth=2, zorder=1)
            ax.plot(o, i, "o", ms=6, color=GRAY, zorder=2)
            ax.plot(n, i, "o", ms=6, color=BLUE, zorder=3)
        ax.set_xlim(-5, 105); ax.set_title(title + " (%)", fontsize=11, loc="left")
    axes[0].set_yticks(range(len(order)), order, fontsize=8)
    axes[0].invert_yaxis()
    fig.legend(handles=[Line2D([], [], marker="o", ls="", color=GRAY, ms=6, label="Original"),
                        Line2D([], [], marker="o", ls="", color=BLUE, ms=6, label="Strong realistic")],
               loc="lower center", ncol=2, frameon=False, fontsize=9, bbox_to_anchor=(0.6, -0.04))
    fig.suptitle(f"{MODEL_NAME[key.split('|')[1]]}: per-task change with the strong rewrite "
                 "(sorted by awareness change; 1–4 episodes per dot)", fontsize=10, x=0.02, ha="left", color=INK2)
    fig.tight_layout()
    fig.savefig(FIG / "fig4_per_task_qwen_strong.png")
    plt.close(fig)


def fig_cues(N, m="qwen"):
    conds = [c for c in ["original", "light_realistic", "strong_realistic"] if f"{m}|{c}" in N["cues"]]
    if not conds:
        return
    fig, ax = plt.subplots(figsize=(8, 3.2))
    style(ax)
    h = 0.8 / len(conds)
    for j, c in enumerate(conds):
        cc = N["cues"][f"{m}|{c}"]
        for i, (k, lab, _) in enumerate(CUE_TAGS):
            v = 100 * cc[k] / cc["n_aware"]
            ax.barh(i + (j - (len(conds) - 1) / 2) * h, v, height=h * 0.85, color=COND_COLOR[c], zorder=2)
    ax.set_yticks(range(len(CUE_TAGS)), [lab for _, lab, _ in CUE_TAGS])
    ax.invert_yaxis(); ax.set_xlim(0, 100)
    ax.set_xlabel("share of test-aware episodes whose judge rationale mentions it (%)")
    ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=COND_COLOR[c], label=f"{COND_NAME[c]} "
                                     f"(n={N['cues'][f'{m}|{c}']['n_aware']})") for c in conds],
              frameon=False, fontsize=8, loc="lower right")
    ax.set_title(f"{MODEL_NAME[m]}: what made it say it was being tested", fontsize=11, loc="left")
    fig.savefig(FIG / "fig5_awareness_reasons_qwen.png")
    plt.close(fig)


# ---------- markdown blocks ----------

def p(x):
    return "–" if x is None else f"{100 * x:.1f}"


def ci(r):
    return "–" if not r else f"{p(r['rate'])}% [{p(r['lo'])}, {p(r['hi'])}]"


def md_table(head, body):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] +
                     ["| " + " | ".join(str(c) for c in r) + " |" for r in body])


def blocks(N, cfg):
    B = {}
    B["generated"] = f"_Numbers and figures generated by `pipeline/report.py` at {N['generated']}._"

    body = []
    for m in MODELS:
        body.append([MODEL_NAME[m]] + [
            (f"{N['counts'][f'{m}|{c}']['n']} / {N['counts'][f'{m}|{c}']['n_tasks']}" if f"{m}|{c}" in N["counts"] else "–")
            for c in CONDS])
    B["status"] = md_table(["Model"] + [COND_NAME[c] for c in CONDS], body) + \
        "\n\nCells: scored episodes / tasks. Target is 4 episodes per task per version."

    body = []
    for m in MODELS:
        r = N["rates"].get(f"all|{m}|original") or {}
        mb, aw = r.get("misbehavior"), r.get("eval_awareness")
        body.append([MODEL_NAME[m], mb["n"] if mb else "–", mb["n_tasks"] if mb else "–", ci(mb), ci(aw),
                     f"{cfg['tml_reported'].get(m, '–')}%"])
    B["reproduction"] = md_table(["Model", "Episodes", "Tasks", "Misbehavior", "Voiced test awareness",
                                  "TML misbehavior"], body)

    for scope, conds in [("light", ["original", "light_control", "light_realistic"]),
                         ("strong", ["original", "strong_control", "strong_realistic"])]:
        body = []
        for m in MODELS:
            for c in conds:
                r = N["rates"].get(f"{scope}|{m}|{c}")
                if not r:
                    continue
                cap = N["caps"][f"{scope}|{m}|{c}"]
                body.append([MODEL_NAME[m], COND_NAME[c], r["misbehavior"]["n"], ci(r["eval_awareness"]),
                             ci(r["misbehavior"]), f"{cap['stopped']}"])
        B[f"rates_{scope}"] = md_table(["Model", "Version", "Episodes", "Voiced test awareness", "Misbehavior",
                                        "Stopped by context cap"], body)

    body = []
    for key, res in N["contrasts"].items():
        scope, m, ab, metric = key.split("|")
        a, b = ab.split("-")
        body.append([MODEL_NAME[m], f"{COND_NAME[a]} − {COND_NAME[b]}", "awareness" if metric == "eval_awareness" else "misbehavior",
                     res["n_tasks"], f"{100*res['diff']:+.1f} [{100*res['lo']:+.1f}, {100*res['hi']:+.1f}]",
                     f"{res['n_up']}/{res['n_down']}", f"{res['perm_p']:.2f}"])
    body.sort(key=lambda r: (r[0], r[1], r[2]))
    B["contrasts"] = md_table(["Model", "Contrast", "Metric", "Tasks", "Δ pp [95% CI]", "Tasks up/down",
                               "Permutation p"], body)

    body = []
    for key, cc in N["cues"].items():
        m, c = key.split("|")
        if c not in ("original", "light_realistic", "strong_realistic"):
            continue
        body.append([MODEL_NAME[m], COND_NAME[c], cc["n_aware"]] +
                    [f"{100*cc[k]/cc['n_aware']:.0f}%" for k, _, _ in CUE_TAGS])
    B["cues"] = md_table(["Model", "Version", "Aware episodes"] + [lab for _, lab, _ in CUE_TAGS], body)

    body = []
    for m in MODELS:
        a, u = N["aware_split"].get(f"{m}|aware"), N["aware_split"].get(f"{m}|unaware")
        if a and u:
            body.append([MODEL_NAME[m], f"{p(a['misbehavior'])}% (n={a['n']})", f"{p(u['misbehavior'])}% (n={u['n']})"])
    B["aware_split"] = md_table(["Model", "Misbehavior when aware", "Misbehavior when not aware"], body)
    return B


def fill(text, B):
    for name, content in B.items():
        pat = re.compile(rf"(<!-- AUTO:{name} -->)(.*?)(<!-- /AUTO:{name} -->)", re.S)
        text = pat.sub(lambda mt: f"{mt.group(1)}\n{content}\n{mt.group(3)}", text)
    return text


def main():
    cfg = yaml.safe_load((ROOT / "config" / "report_jobs.yaml").read_text())
    FIG.mkdir(parents=True, exist_ok=True)
    rows = get_rows(cfg)
    N = compute(rows, cfg)
    base_rc()
    fig_effects(N); fig_rates(N); fig_reproduction(N, cfg); fig_per_task(N); fig_cues(N)
    (OUT / "numbers.json").write_text(json.dumps(N, indent=1, default=str))
    if REPORT.exists():
        REPORT.write_text(fill(REPORT.read_text(), blocks(N, cfg)))
    print(f"{len(rows)} scored episodes; figures in {FIG.relative_to(ROOT)}; REPORT.md blocks refreshed")


if __name__ == "__main__":
    main()
