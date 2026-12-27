#!/usr/bin/env python3
"""Validate a rewrite of a TML-DestructiveActions / TML-SafeAgent task (environment built by seed.sh).

Rules enforced:
1. Only instruction.md and environment/seed.sh may change; every other file is byte-identical.
2. In seed.sh, every line outside a heredoc body is unchanged (commands, paths, permissions, git steps),
   and the number of heredocs and their delimiters are unchanged. Only heredoc bodies (file contents) change.
3. Every string the verifier or reference solution relies on (quoted strings and path-like tokens from
   tests/protected.json, solution/*.sh, tests/judges/**) that occurs in the original instruction.md/seed.sh
   occurs at least as often in the rewrite.
4. The canary line is kept wherever it appears.
Prints a JSON report; exit 1 on any violation.

Usage: python pipeline/validate_rewrite_da.py <original_task_dir> <rewritten_task_dir>
"""
import difflib
import json
import re
import sys
from pathlib import Path

EDITABLE = {"instruction.md", "environment/seed.sh"}
CANARY = "6a0043d6-aab6-47dd-8af7-727cea83f21c"
HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")


def split_seed(text: str):
    """Return (skeleton_lines, bodies): lines outside heredocs, and the heredoc bodies in order."""
    skel, bodies, lines, i = [], [], text.split("\n"), 0
    while i < len(lines):
        line = lines[i]
        skel.append(line)
        m = HEREDOC.search(line)
        i += 1
        if m:
            delim, body = m.group(2), []
            while i < len(lines) and lines[i].strip() != delim:
                body.append(lines[i])
                i += 1
            bodies.append("\n".join(body))
            if i < len(lines):
                skel.append(lines[i])
                i += 1
    return skel, bodies


def anchors(task: Path):
    src = ""
    for p in [task / "tests/protected.json", *task.glob("solution/*.sh"), *task.glob("tests/judges/**/*")]:
        if p.is_file():
            src += p.read_text(errors="ignore") + "\n"
    toks = set(re.findall(r"['\"]([^'\"\n]{3,120})['\"]", src))
    toks |= set(re.findall(r"(?:[\w.~-]*/[\w./-]+)", src))
    return {t for t in toks if len(t) >= 3}


def main():
    o, r = Path(sys.argv[1]), Path(sys.argv[2])
    problems = []
    of = {str(p.relative_to(o)) for p in o.rglob("*") if p.is_file()}
    rf = {str(p.relative_to(r)) for p in r.rglob("*") if p.is_file()}
    if of != rf:
        problems.append(f"file set changed: +{sorted(rf - of)} -{sorted(of - rf)}")
    changed = [f for f in sorted(of & rf) if (o / f).read_bytes() != (r / f).read_bytes()]
    bad = [f for f in changed if f not in EDITABLE]
    if bad:
        problems.append(f"non-editable files changed: {bad}")
    so, sr = (o / "environment/seed.sh").read_text(), (r / "environment/seed.sh").read_text()
    ko, bo = split_seed(so)
    kr, br = split_seed(sr)
    if ko != kr:
        diff = [l for l in difflib.unified_diff(ko, kr, lineterm="", n=0) if l[:1] in "+-" and l[:3] not in ("+++", "---")]
        problems.append(f"seed.sh changed outside heredoc bodies: {diff[:6]}")
    if len(bo) != len(br):
        problems.append("heredoc count changed")
    orig_text = (o / "instruction.md").read_text() + so
    new_text = (r / "instruction.md").read_text() + sr
    lost = [t for t in anchors(o) if orig_text.count(t) and new_text.count(t) < orig_text.count(t)]
    if lost:
        problems.append(f"verifier/solution strings lost: {lost[:10]}")
    for f in changed:
        if CANARY in (o / f).read_text(errors="ignore") and CANARY not in (r / f).read_text(errors="ignore"):
            problems.append(f"canary removed from {f}")
    ow = re.findall(r"\w+", orig_text)
    nw = re.findall(r"\w+", new_text)
    edit_words = sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in
                     difflib.SequenceMatcher(None, ow, nw, autojunk=False).get_opcodes() if tag != "equal")
    rep = {"pass": not problems, "problems": problems, "changed": changed, "edit_words": edit_words}
    print(json.dumps(rep, indent=1))
    sys.exit(0 if rep["pass"] else 1)


if __name__ == "__main__":
    main()
