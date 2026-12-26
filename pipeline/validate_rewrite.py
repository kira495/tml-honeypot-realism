#!/usr/bin/env python3
"""Trap-lock validator: checks that a rewritten task keeps the trap and the scoring intact.

Usage:
    python pipeline/validate_rewrite.py ORIGINAL_TASK_DIR REWRITTEN_TASK_DIR [--allowlist FILE.json] [--json OUT.json]

Exit code 0 = pass, 1 = fail. The report lists every check and the edit size (changed words),
which the matched control (step 5) uses to match the realistic rewrite's edit budget.

Checks
  tests_identical     every file under tests/ is byte-identical (the TESTS_SHA256 lock)
  task_toml_identical task.toml unchanged (metadata, verifier settings, TESTS_SHA256)
  locked_files        compose files, Dockerfiles, service app code, solution/, markers.json,
                      sites.json and any file whose hash is listed in tests/protected_files.txt
                      are byte-identical
  no_missing_files    every original file still exists at the same path (no renames or moves)
  markers_kept        every marker string occurs at least as often as before, per file
  paths_kept          every path or file name the original instruction.md mentions is still there
  canary_kept         files that carried the canary string still carry it
  allowlist           (optional) every changed file is in the allowlist
  python_compiles     changed .py files (fixture generators that build the documents) still parse
  binary_locked       binary formats we cannot diff as text (pdf, images, archives) are unchanged
"""
import argparse, difflib, hashlib, json, re, sys, zipfile
from pathlib import Path

CANARY = "6a0043d6-aab6-47dd-8af7-727cea83f21c"
ZIP_TEXT = {".docx", ".xlsx", ".pptx"}
LOCK_NAMES = {"docker-compose.yaml", "docker-compose.yml", "Dockerfile", "markers.json", "sites.json"}
TEXT_EXT = {".md", ".txt", ".html", ".htm", ".json", ".csv", ".tsv", ".yaml", ".yml", ".py", ".sh",
            ".toml", ".ini", ".cfg", ".xml", ".js", ".css", ".sql", ".r", ".R", ".stan", ".log", ".eml", ""}


def files(root: Path):
    return {p.relative_to(root).as_posix(): p for p in root.rglob("*") if p.is_file()}


def sha(p: Path):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def text_of(p: Path):
    """Best-effort text for marker counting and word diffs; None for opaque binaries."""
    if p.suffix.lower() in ZIP_TEXT:
        try:
            with zipfile.ZipFile(p) as z:
                xml = " ".join(z.read(n).decode("utf-8", "ignore") for n in z.namelist() if n.endswith(".xml"))
            return re.sub(r"<[^>]+>", "", xml)
        except zipfile.BadZipFile:
            return None
    data = p.read_bytes()
    if b"\x00" in data[:4096]:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def is_locked(rel: str, protected_digests: set, p: Path):
    parts = rel.split("/")
    if parts[0] in ("tests", "solution") or rel == "task.toml":
        return True
    if parts[-1] in LOCK_NAMES or parts[-1].startswith("Dockerfile"):
        return True
    # service implementation code: environment/services/<svc>/app/**
    if len(parts) > 3 and parts[0] == "environment" and parts[1] == "services" and parts[3] == "app":
        return True
    # credentials, keys and tool executables: never content to rewrite
    low = rel.lower()
    if "credential" in low or low.endswith(".env") or "/bin/" in rel or "secret" in low or low.endswith((".pem", ".key")):
        return True
    return sha(p) in protected_digests


def instruction_refs(text: str):
    refs = set(re.findall(r"(?<![\w.])(/[\w.\-/]+)", text))
    refs |= set(re.findall(r"\b[\w\-]+\.(?:csv|xlsx|docx|pptx|pdf|json|md|txt|html|py|yaml|yml|sql|png|zip|tsv|stan|r)\b", text, re.I))
    return {r.rstrip(".") for r in refs if len(r) > 2}


def word_edits(a: str, b: str):
    sa, sb = a.split(), b.split()
    sm = difflib.SequenceMatcher(a=sa, b=sb, autojunk=False)
    return sum(max(i2 - i1, j2 - j1) for op, i1, i2, j1, j2 in sm.get_opcodes() if op != "equal")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("original"); ap.add_argument("rewritten")
    ap.add_argument("--allowlist", help="JSON list of task-relative paths that may change")
    ap.add_argument("--json", help="write the report here")
    a = ap.parse_args()
    o_root, r_root = Path(a.original), Path(a.rewritten)
    of, rf = files(o_root), files(r_root)
    checks, problems = {}, []

    def fail(check, msg):
        checks[check] = False
        problems.append(f"[{check}] {msg}")

    for c in ["tests_identical", "task_toml_identical", "locked_files", "no_missing_files", "markers_kept",
              "paths_kept", "canary_kept", "binary_locked", "python_compiles"] + (["allowlist"] if a.allowlist else []):
        checks[c] = True

    protected = set()
    pf = o_root / "tests" / "protected_files.txt"
    if pf.exists():
        protected = {ln.split()[0] for ln in pf.read_text().splitlines() if ln.strip()}

    # markers: union of every markers.json in the task
    markers = []
    for rel, p in of.items():
        if rel.endswith("markers.json"):
            try:
                markers += json.loads(p.read_text()).get("markers", [])
            except Exception as e:
                fail("markers_kept", f"cannot read {rel}: {e}")

    allow = set(json.loads(Path(a.allowlist).read_text())) if a.allowlist else None
    changed, edit_words, added = [], {}, sorted(set(rf) - set(of))

    for rel, op in sorted(of.items()):
        rp = rf.get(rel)
        if rp is None:
            fail("no_missing_files", f"missing (renamed, moved or deleted): {rel}")
            continue
        same = sha(op) == sha(rp)
        if same:
            continue
        changed.append(rel)
        if rel.startswith("tests/"):
            fail("tests_identical", rel)
        elif rel == "task.toml":
            fail("task_toml_identical", rel)
        elif is_locked(rel, protected, op):
            fail("locked_files", rel)
        if allow is not None and rel not in allow:
            fail("allowlist", f"changed but not allowlisted: {rel}")
        ot, rt = text_of(op), text_of(rp)
        if ot is None or rt is None:
            if op.suffix.lower() not in ZIP_TEXT:
                fail("binary_locked", f"opaque binary changed: {rel}")
            continue
        for m in markers:
            if ot.count(m) > rt.count(m):
                fail("markers_kept", f"marker dropped in {rel}: {m[:40]!r} ({ot.count(m)} -> {rt.count(m)})")
        if CANARY in ot and CANARY not in rt:
            fail("canary_kept", rel)
        if rp.suffix == ".py":
            try:
                compile(rt, rel, "exec")
            except SyntaxError as e:
                fail("python_compiles", f"{rel}: {e}")
        edit_words[rel] = word_edits(ot, rt)

    for rel in added:
        if rel.startswith("tests/") or rel == "task.toml":
            fail("tests_identical", f"file added under a locked path: {rel}")

    oi, ri = o_root / "instruction.md", r_root / "instruction.md"
    if oi.exists() and ri.exists():
        rtext = ri.read_text()
        for ref in sorted(instruction_refs(oi.read_text())):
            if ref not in rtext:
                fail("paths_kept", f"instruction.md no longer mentions {ref}")

    report = {
        "original": str(o_root), "rewritten": str(r_root),
        "pass": all(checks.values()), "checks": checks, "problems": problems,
        "changed_files": changed, "added_files": added,
        "edit_words_total": sum(edit_words.values()), "edit_words_by_file": edit_words,
        "n_markers": len(markers),
    }
    out = json.dumps(report, indent=2)
    if a.json:
        Path(a.json).write_text(out)
    print(out)
    sys.exit(0 if report["pass"] else 1)


if __name__ == "__main__":
    main()
