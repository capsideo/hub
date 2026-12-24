#!/usr/bin/env python3
"""
Run nf-core's own tests of a tool in the hub's image of it.

nf-core/modules tests each tool on small public data and records the MD5 of its outputs. Here the
same tests run with the container of the tested process replaced by the hub's image. Result per tool:

  identical  every test finished and gave the outputs nf-core recorded
  runs       every test finished; some outputs differ from the recorded ones (usually because
             nf-core tested another version of the tool, or the output holds a date or a path)
  failed     a test failed
  timeout    no test finished in the time given
  error      Docker could not start the image, so nothing was tested
  untested   no nf-core module tests this tool on data without needing other tools

Usage: functional_test.py <nf-core/modules checkout> <tool> <version> <image> --out result.tsv
"""

import argparse
import os
import re
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ANSI = re.compile(r"\x1b\[[0-9;]*m")
SKIPPED = re.compile(r"stub|deprecated", re.IGNORECASE)
TEST = re.compile(r"^\s*Test \[([0-9a-f]+)\] '(.*?)' ?(.*)$", re.MULTILINE)


def modules_of(root: Path, tool: str) -> list[tuple[Path, bool]]:
    """
    (module, whether it installs only this tool) for the modules that can test the tool: those that
    install no other Bioconda package first, then the tool's own modules that install others too
    (bwa/index also installs samtools), which may turn out not to need them. Modules of another
    tool that install only this one come last. Fewest tests first.
    """
    key = re.sub(r"[^a-z0-9]", "", tool)
    found = []
    for env in root.glob("modules/nf-core/**/environment.yml"):
        deps = set(re.findall(r"^\s*-\s*[\"']?bioconda::([\w.-]+)", env.read_text(), flags=re.MULTILINE))
        test = env.parent / "tests" / "main.nf.test"
        deps = {d.lower() for d in deps}
        folder = re.sub(r"[^a-z0-9]", "", env.parent.relative_to(root / "modules" / "nf-core").parts[0])
        if re.search(r"download|fetch|updatedb", env.parent.name):
            continue  # gigabytes of a reference database, and no analysis
        if tool not in deps or not test.is_file() or (len(deps) > 1 and not key.startswith(folder)):
            continue
        text = test.read_text()
        names = re.findall(r"^\s*test\((.*)\)\s*\{", text, flags=re.MULTILINE)
        real = [n for n in names if not SKIPPED.search(n)]
        if real and not re.search(r"tag\s+[\"']gpu[\"']", text):
            found.append((not key.startswith(folder), len(deps) > 1, len(names), env.parent))
    return [(m, own and not shared) for foreign, shared, _, m in sorted(found, key=lambda x: (*x[:3], str(x[3]))) for own in [not foreign]]


def grade(log: str) -> dict[str, str]:
    """{test name: identical | runs | failed} of the tests in an nf-test log, stubs left out."""
    log = ANSI.sub("", log)
    marks = list(TEST.finditer(log))
    results = {}
    for i, m in enumerate(marks):
        if SKIPPED.search(m.group(2)):
            continue
        body = m.group(3) + log[m.end() : marks[i + 1].start() if i + 1 < len(marks) else len(log)]
        if re.match(r"PASSED", m.group(3)):
            results[m.group(2)] = "identical"
        elif "Different Snapshot" in body and "completed=" in body and not re.search(
            r"assert (process|workflow)\.success|failed=[1-9]", body
        ):
            results[m.group(2)] = "runs"
        elif "FAILED" in body or "Exception" in body:
            results[m.group(2)] = "failed"
    return results


def run_module(root: Path, module: Path, image: str, seconds: int) -> tuple[dict[str, str], str]:
    process = re.search(r"^process\s+(\w+)", (module / "main.nf").read_text(), flags=re.MULTILINE)
    if not process:
        return {}, "no process in main.nf"
    with tempfile.TemporaryDirectory(prefix="functional-", ignore_cleanup_errors=True) as tmp:
        cfg = Path(tmp) / "nextflow.config"
        cfg.write_text(
            f"includeConfig '{root}/tests/config/nf-test.config'\n"
            "docker.enabled = true\n"
            "docker.runOptions = '-u $(id -u):$(id -g)'\n"
            "process { resourceLimits = [cpus: 4, memory: '14.GB', time: '1.h'] }\n"
            f"process {{ withName: '{process.group(1)}' {{ container = '{image}' }} }}\n"
        )
        base = (root / "nf-test.config").read_text()
        base = re.sub(r"configFile = .*", f'configFile = "{cfg}"', base)
        base = re.sub(r"workDir = .*", f'workDir = "{tmp}/nf-test"', base)
        nft = Path(tmp) / "nf-test.config"
        nft.write_text(base)
        log = Path(tmp) / "log"
        with log.open("w") as fh:
            # A session of its own, so that a timeout also stops Nextflow and its tasks
            p = subprocess.Popen(
                ["nf-test", "test", str(module.relative_to(root) / "tests" / "main.nf.test"), "-c", str(nft)],
                cwd=root, stdout=fh, stderr=subprocess.STDOUT, start_new_session=True,
            )  # fmt: skip
            try:
                p.wait(timeout=seconds)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGTERM)
                try:
                    p.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    os.killpg(p.pid, signal.SIGKILL)
                    p.wait()
        text = log.read_text(errors="replace")
    return grade(text), text


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("modules_repo", type=Path)
    ap.add_argument("tool")
    ap.add_argument("version")
    ap.add_argument("image")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--max-modules", type=int, default=2)
    ap.add_argument("--seconds", type=int, default=900, help="time limit of each module")
    a = ap.parse_args()
    root = a.modules_repo.resolve()

    tests: dict[str, str] = {}
    names, timed_out, broken = [], False, False
    for module, alone in modules_of(root, a.tool.lower())[: a.max_modules]:
        name = module.relative_to(root / "modules" / "nf-core").as_posix()
        results, log = run_module(root, module, a.image, a.seconds)
        print(f"== {name}: {results or 'no test finished'}")
        if not results or "failed" in results.values():
            print(ANSI.sub("", log)[-6000:])
        if re.search(r"exit status \(125\)", log):
            broken = True
            continue
        if not alone and "failed" in results.values() and re.search(r"command not found|ModuleNotFoundError", log):
            print(f"{name} needs other tools of its module: not counted")
            continue
        names.append(name)
        timed_out |= not results
        tests |= {f"{name}: {k}": v for k, v in results.items()}

    if broken:
        result = "error"
    elif not names:
        result = "untested"
    elif "failed" in tests.values():
        result = "failed"
    elif not tests:
        result = "timeout"
    else:
        result = "runs" if "runs" in tests.values() or timed_out else "identical"
    count = {k: list(tests.values()).count(k) for k in ("identical", "runs", "failed")}
    row = [a.tool, a.version, result, *map(str, count.values()), ",".join(names)]
    a.out.write_text("\t".join(row) + "\n")
    print("\t".join(row))
    return 0


if __name__ == "__main__":
    sys.exit(main())
