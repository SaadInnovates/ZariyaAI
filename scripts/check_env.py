"""Zariya environment prerequisite checker.

Uses only the Python standard library, so it runs before any project
dependencies are installed.

Usage (from the repository root):
    python scripts/check_env.py
    python scripts/check_env.py --json artifacts/notebook_runs/env_check.json

Exit code is 0 when everything needed for the *current* sprint is present,
1 when a required tool is missing. Tools needed only in later sprints are
reported as WARN, never as failures.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

# Project standards (see docs/decisions/ADR-0002-runtime-and-version-baseline.md)
PROJECT_PYTHON = (3, 12)
SPARK_SUPPORTED_JAVA = {17, 21, 25}  # Spark 4.3.0 docs: "Spark runs on Java 17/21/25"
MIN_NODE_MAJOR = 20
RECOMMENDED_RAM_GB = 8.0


@dataclass
class Check:
    name: str
    status: str  # OK | WARN | MISSING | INFO
    detail: str
    needed_for: str


def run(cmd: list[str], timeout: int = 20) -> tuple[int, str]:
    """Run a command and return (exit_code, combined_output). Never raises."""
    exe = shutil.which(cmd[0])
    if exe is None:
        return 127, ""
    try:
        proc = subprocess.run(
            [exe, *cmd[1:]],
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
        )
        return proc.returncode, (proc.stdout + proc.stderr).strip()
    except (subprocess.TimeoutExpired, OSError) as exc:
        return 1, str(exc)


def first_line(text: str) -> str:
    return text.splitlines()[0] if text else ""


def check_python() -> Check:
    v = sys.version_info
    current = f"{v.major}.{v.minor}.{v.micro}"
    if (v.major, v.minor) == PROJECT_PYTHON:
        return Check("python (this interpreter)", "OK", current, "all Python work")
    return Check(
        "python (this interpreter)",
        "WARN",
        f"{current}; project standard is {PROJECT_PYTHON[0]}.{PROJECT_PYTHON[1]} "
        "(the uv-managed venv provides it - see README)",
        "all Python work",
    )


def check_uv() -> list[Check]:
    code, out = run(["uv", "--version"])
    if code != 0:
        return [Check("uv", "MISSING", "install: https://docs.astral.sh/uv/", "Python envs (Sprint 1+)")]
    checks = [Check("uv", "OK", first_line(out), "Python envs (Sprint 1+)")]
    code, out = run(["uv", "python", "find", f"{PROJECT_PYTHON[0]}.{PROJECT_PYTHON[1]}"])
    if code == 0 and out:
        checks.append(Check("uv python 3.12", "OK", first_line(out), "project venv"))
    else:
        checks.append(Check("uv python 3.12", "WARN", "run: uv python install 3.12", "project venv"))
    return checks


def check_simple(name: str, cmd: list[str], needed_for: str, required: bool = False) -> Check:
    code, out = run(cmd)
    if code == 0:
        return Check(name, "OK", first_line(out), needed_for)
    return Check(name, "MISSING" if required else "WARN", "not found on PATH", needed_for)


def check_node() -> Check:
    code, out = run(["node", "--version"])
    if code != 0:
        return Check("node", "WARN", "not found on PATH", "frontend (Sprint 5)")
    m = re.match(r"v(\d+)", out)
    major = int(m.group(1)) if m else 0
    status = "OK" if major >= MIN_NODE_MAJOR else "WARN"
    return Check("node", status, out, "frontend (Sprint 5)")


def check_docker() -> list[Check]:
    code, out = run(["docker", "--version"])
    if code != 0:
        return [Check("docker", "WARN", "Docker not installed", "PostgreSQL (Sprint 2), deployment")]
    checks = [Check("docker CLI", "OK", first_line(out), "PostgreSQL (Sprint 2), deployment")]
    code, out = run(["docker", "info", "--format", "{{.ServerVersion}}"], timeout=30)
    if code == 0 and out and "error" not in out.lower():
        checks.append(Check("docker daemon", "OK", f"server {first_line(out)}", "PostgreSQL (Sprint 2)"))
    else:
        checks.append(
            Check("docker daemon", "WARN", "not running - start Docker Desktop", "PostgreSQL (Sprint 2)")
        )
    code, out = run(["docker", "compose", "version"])
    checks.append(
        Check("docker compose", "OK" if code == 0 else "WARN", first_line(out) or "not available", "Sprint 2+")
    )
    return checks


def check_java() -> list[Check]:
    checks: list[Check] = []
    code, out = run(["java", "-version"])
    if code != 0:
        checks.append(Check("java", "WARN", "no JDK on PATH", "PySpark experiment (Sprint 2)"))
    else:
        m = re.search(r'version "(\d+)(?:\.(\d+))?', out)
        major = int(m.group(1)) if m else 0
        vendor_line = out.splitlines()[1] if len(out.splitlines()) > 1 else ""
        ok = major in SPARK_SUPPORTED_JAVA
        checks.append(
            Check(
                "java",
                "OK" if ok else "WARN",
                f"major {major} ({vendor_line.strip()})"
                + ("" if ok else f" - Spark 4.3 needs one of {sorted(SPARK_SUPPORTED_JAVA)}"),
                "PySpark experiment (Sprint 2)",
            )
        )
    spark_java = os.environ.get("SPARK_JAVA_HOME") or os.environ.get("JAVA_HOME", "")
    java_exe = Path(spark_java, "bin", "java.exe" if platform.system() == "Windows" else "java")
    if java_exe.exists():
        code, mods = run([str(java_exe), "--list-modules"])
        has_vector = "jdk.incubator.vector" in mods
        checks.append(Check("Spark JDK modules", "OK" if has_vector else "WARN",
                            f"{java_exe.parent.parent}: jdk.incubator.vector {'present' if has_vector else 'MISSING (Spark 4 will not start; set SPARK_JAVA_HOME to a full JDK)'}",
                            "PySpark experiment (Sprint 2)"))
    java_home = os.environ.get("JAVA_HOME", "")
    checks.append(
        Check(
            "JAVA_HOME",
            "OK" if java_home and Path(java_home).exists() else "WARN",
            java_home or "not set",
            "PySpark experiment (Sprint 2)",
        )
    )
    if platform.system() == "Windows":
        hadoop_home = os.environ.get("HADOOP_HOME", "")
        winutils = Path(hadoop_home, "bin", "winutils.exe") if hadoop_home else None
        if winutils and winutils.exists():
            checks.append(Check("HADOOP_HOME + winutils", "OK", str(winutils), "PySpark file writes on Windows"))
        else:
            checks.append(
                Check(
                    "HADOOP_HOME + winutils",
                    "WARN",
                    "not configured - may be needed for Spark file writes on Windows; "
                    "see docs/PYSPARK_ETL_DECISION.md",
                    "PySpark file writes on Windows",
                )
            )
    return checks


def total_ram_gb() -> float | None:
    try:
        if platform.system() == "Windows":

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))  # type: ignore[attr-defined]
            return stat.ullTotalPhys / 1024**3
        meminfo = Path("/proc/meminfo")
        if meminfo.exists():
            kb = int(re.search(r"MemTotal:\s+(\d+)", meminfo.read_text()).group(1))  # type: ignore[union-attr]
            return kb / 1024**2
    except Exception:  # noqa: BLE001 - diagnostic script, never crash
        return None
    return None


def check_resources() -> list[Check]:
    checks: list[Check] = []
    ram = total_ram_gb()
    if ram is not None:
        checks.append(
            Check(
                "RAM",
                "OK" if ram >= RECOMMENDED_RAM_GB else "WARN",
                f"{ram:.1f} GB"
                + ("" if ram >= RECOMMENDED_RAM_GB else " - run services selectively; cap Spark driver memory"),
                "running the full stack locally",
            )
        )
    checks.append(Check("CPU cores", "INFO", str(os.cpu_count()), "model training"))
    free_gb = shutil.disk_usage(REPO_ROOT).free / 1024**3
    checks.append(
        Check("disk free", "OK" if free_gb >= 20 else "WARN", f"{free_gb:.1f} GB", "data, Docker images, models")
    )
    gpu = shutil.which("nvidia-smi")
    checks.append(
        Check("NVIDIA GPU", "INFO", "nvidia-smi found" if gpu else "none detected - DL training on CPU", "DL (Sprint 4)")
    )
    return checks


def check_repo_files() -> list[Check]:
    env_file = REPO_ROOT / ".env"
    return [
        Check(
            ".env",
            "OK" if env_file.exists() else "WARN",
            "present" if env_file.exists() else "copy .env.example to .env when Sprint 2 starts",
            "services (Sprint 2+)",
        )
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description="Check Zariya development prerequisites.")
    parser.add_argument("--json", type=Path, help="Also write results to this JSON file.")
    args = parser.parse_args()

    checks: list[Check] = [check_python()]
    checks += check_uv()
    checks.append(check_simple("git", ["git", "--version"], "version control", required=True))
    checks.append(check_node())
    checks.append(check_simple("npm", ["npm", "--version"], "frontend (Sprint 5)"))
    checks += check_docker()
    checks += check_java()
    checks.append(check_simple("psql (optional)", ["psql", "--version"], "DB inspection; Docker image has it"))
    checks += check_resources()
    checks += check_repo_files()

    width = max(len(c.name) for c in checks)
    print(f"Zariya environment check - {platform.system()} {platform.release()} - repo: {REPO_ROOT}\n")
    for c in checks:
        print(f"[{c.status:<7}] {c.name:<{width}}  {c.detail}   (needed for: {c.needed_for})")

    missing_required = [c for c in checks if c.status == "MISSING"]
    warns = [c for c in checks if c.status == "WARN"]
    print(f"\nSummary: {len(missing_required)} required missing, {len(warns)} warnings.")

    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "checked_at_utc": datetime.now(timezone.utc).isoformat(),
            "platform": platform.platform(),
            "checks": [asdict(c) for c in checks],
        }
        args.json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"Wrote {args.json}")

    return 1 if missing_required else 0


if __name__ == "__main__":
    sys.exit(main())
