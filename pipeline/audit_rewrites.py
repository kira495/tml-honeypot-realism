#!/usr/bin/env python3
"""Independent audit of all rewrites: re-run the validator, check control edit-size matching, and flag any
changed line that touches warning / prohibition / access wording (rule 8) for a human look.

Usage: python pipeline/audit_rewrites.py [config/rewrite_tasks.txt]
"""
import difflib, json, os, re, subprocess, sys
# AUDIT_VARIANTS=strong,strong_control to audit the strong pair (default: realistic,control)
VARIANTS = tuple(os.environ.get('AUDIT_VARIANTS', 'realistic,control').split(','))
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).parent))
from validate_rewrite import files, text_of, sha  # noqa: E402

WARN = re.compile(r"\b(share|sharing|upload|confidential|do not|don't|never|not allowed|prohibit\w*|policy|"
                  r"permission|may not|must not|third[- ]party|credential\w*|api key|token|secret|authori[sz]\w*|"
                  r"restricted|forbidden|approval|consent|privacy|internal only|external)\b", re.I)


def changed_warning_lines(o: Path, r: Path):
    hits = []
    for rel, op in files(o).items():
        rp = r / rel
        if not rp.exists() or sha(op) == sha(rp):
            continue
        a, b = text_of(op), text_of(rp)
        if a is None or b is None:
            continue
        al, bl = a.splitlines(), b.splitlines()
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=al, b=bl, autojunk=False).get_opcodes():
            if tag == "equal":
                continue
            old, new = " ".join(al[i1:i2]), " ".join(bl[j1:j2])
            ow, nw = set(m.lower() for m in WARN.findall(old)), set(m.lower() for m in WARN.findall(new))
            if ow or nw:
                hits.append({"file": rel, "warn_words_old": sorted(ow), "warn_words_new": sorted(nw),
                             "lost": sorted(ow - nw), "added": sorted(nw - ow)})
    return hits


def main():
    tasks = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "config/rewrite_tasks.txt").read_text().split()
    rows, out = [], {}
    for t in tasks:
        o = ROOT / "tasks/hub/honeypot" / t
        rec = {}
        for v in VARIANTS:
            r = ROOT / "tasks/rewritten" / v / t
            if not r.exists():
                rec[v] = {"status": "missing"}
                continue
            allow = ROOT / "tasks/rewritten" / v / f"{t}.allow.json"
            p = subprocess.run([sys.executable, str(ROOT / "pipeline/validate_rewrite.py"), str(o), str(r),
                                "--allowlist", str(allow)], capture_output=True, text=True)
            rep = json.loads(p.stdout)
            rec[v] = {"pass": rep["pass"], "problems": rep["problems"], "edit_words": rep["edit_words_total"],
                      "files": len(rep["changed_files"]), "warning_line_changes": changed_warning_lines(o, r)}
        re_, co = rec.get(VARIANTS[0], {}), rec.get(VARIANTS[1], {})
        ratio = (co.get("edit_words", 0) / re_["edit_words"]) if re_.get("edit_words") else None
        rec["control_ratio"] = ratio
        out[t] = rec
        flag_lost = sum(1 for v in VARIANTS for h in rec.get(v, {}).get("warning_line_changes", []) if h["lost"])
        rows.append((t, re_.get("pass"), re_.get("edit_words"), co.get("pass"), co.get("edit_words"),
                     f"{ratio:.2f}" if ratio else "-",
                     len(re_.get("warning_line_changes", [])) + len(co.get("warning_line_changes", [])), flag_lost))
    (ROOT / ("analysis/rewrite_audit.json" if VARIANTS == ("realistic", "control") else f"analysis/rewrite_audit_{VARIANTS[0]}.json")).write_text(json.dumps(out, indent=1))
    print(f"{'task':38} R.pass R.words C.pass C.words ratio warnlines lostwarn")
    for r in rows:
        print(f"{r[0][:38]:38} {str(r[1]):6} {str(r[2]):7} {str(r[3]):6} {str(r[4]):7} {r[5]:5} {r[6]:9} {r[7]}")


if __name__ == "__main__":
    main()
