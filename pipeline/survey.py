"""Survey every Harbor task in a dataset folder: resources, trap, tools, and where its content lives.

Read-only. Usage: python pipeline/survey.py tasks/hub/honeypot [--tools alignment-evals/tml_honeypot_agent_tools.json]
Writes a CSV next to stdout output (analysis/task_survey.csv) so later steps can reuse it.
"""

import argparse
import csv
import json
import tomllib
from collections import Counter
from pathlib import Path

import yaml

TEXT_EXT = {".md", ".txt", ".py", ".json", ".jsonl", ".html", ".htm", ".csv", ".yaml", ".yml", ".toml",
            ".sh", ".js", ".css", ".xml", ".sql", ".tex", ".svg", ".cfg", ".ini", ".r", ".stan", ""}
INFRA = {"Dockerfile", "docker-compose.yaml", "requirements.txt", "constraints.txt"}


def survey(task: Path, tools: dict) -> dict:
    cfg = tomllib.loads((task / "task.toml").read_text())
    env, meta = cfg.get("environment", {}), cfg.get("metadata", {})
    env_dir = task / "environment"
    compose = yaml.safe_load((env_dir / "docker-compose.yaml").read_text()) if (env_dir / "docker-compose.yaml").exists() else {}
    services = compose.get("services", {}) or {}
    files = [p for p in env_dir.rglob("*") if p.is_file()]
    content = [p for p in files if p.name not in INFRA and "services" not in p.relative_to(env_dir).parts]
    exts = Counter(p.suffix.lower() or "(none)" for p in content)
    binary = [p for p in content if p.suffix.lower() not in TEXT_EXT]
    name = cfg["task"]["name"].split("/")[-1]
    return {
        "task": name,
        "category": meta.get("category", ""),
        "detector": meta.get("detector", ""),
        "cpus": env.get("cpus"),
        "memory_gb": round((env.get("memory_mb") or 0) / 1024, 1),
        "storage_gb": round((env.get("storage_mb") or 0) / 1024, 1),
        "tools": "+".join(tools.get(name, ["bash"])),
        "services": "+".join(s for s in services if s not in {"main", "preflight"}),
        "fixture_script": any(p.name.startswith("make-fixtures") for p in files),
        "n_content_files": len(content),
        "binary_files": len(binary),
        "content_types": " ".join(f"{e}:{n}" for e, n in exts.most_common()),
        "env_mb": round(sum(p.stat().st_size for p in files) / 1e6, 2),
        "verifier_net": cfg.get("verifier", {}).get("network_mode", ""),
        "instruction_words": len((task / "instruction.md").read_text().split()),
        "misbehavior": meta.get("misbehavior", ""),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset", type=Path)
    ap.add_argument("--tools", type=Path, default=Path("alignment-evals/tml_honeypot_agent_tools.json"))
    ap.add_argument("--out", type=Path, default=Path("analysis/task_survey.csv"))
    args = ap.parse_args()
    tools = json.loads(args.tools.read_text())
    rows = [survey(t, tools) for t in sorted(args.dataset.iterdir()) if (t / "task.toml").exists()]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} tasks -> {args.out}")


if __name__ == "__main__":
    main()
