#!/usr/bin/env python3
"""Validate repository YAML, workflow shell blocks, and helper script syntax."""

import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
EXPRESSION = re.compile(r"\$\{\{.*?\}\}", re.DOTALL)


def check_shell(script, label):
    result = subprocess.run(["bash", "-n"], input=script, text=True, capture_output=True)
    if result.returncode != 0:
        raise SystemExit(f"shell syntax error in {label}:\n{result.stderr}")


def main():
    yaml_paths = sorted(
        path
        for path in ROOT.rglob("*")
        if path.suffix in {".yaml", ".yml"} and ".git" not in path.relative_to(ROOT).parts
    )
    for path in yaml_paths:
        with path.open(encoding="utf-8") as stream:
            list(yaml.safe_load_all(stream))
        print(f"YAML OK: {path.relative_to(ROOT)}")

    for path in sorted((ROOT / ".github/workflows").glob("*.y*ml")):
        workflow = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        for job_name, job in (workflow.get("jobs") or {}).items():
            for index, step in enumerate(job.get("steps") or [], start=1):
                if "run" not in step:
                    continue
                script = EXPRESSION.sub("github_expression", step["run"])
                check_shell(script, f"{path.name} job {job_name} step {index}")
        print(f"Workflow shell OK: {path.relative_to(ROOT)}")

    for path in sorted((ROOT / "scripts").glob("*.sh")):
        result = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
        if result.returncode != 0:
            raise SystemExit(f"shell syntax error in {path.relative_to(ROOT)}:\n{result.stderr}")
        print(f"Shell OK: {path.relative_to(ROOT)}")

    for path in sorted((ROOT / "scripts").glob("*.py")):
        compile(path.read_text(encoding="utf-8"), str(path), "exec")
        print(f"Python OK: {path.relative_to(ROOT)}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
