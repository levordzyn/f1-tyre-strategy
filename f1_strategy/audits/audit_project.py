#!/usr/bin/env python
"""Static and database audit for the F1 project.

Checks Python syntax, likely hardcoded credentials, secret-file hygiene, and
FastF1 database integrity. This script never prints secret values.
"""
from __future__ import annotations

import ast
import re
import sqlite3
import sys
from pathlib import Path
from typing import Iterable, List, Tuple

from f1_strategy.paths import DB_PATH, PROJECT_ROOT

ROOT = PROJECT_ROOT
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", "cache", "node_modules", "_local_archive"}
SECRET_FILES = {"credentials.env", ".env"}
SECRET_SUFFIXES = {".key", ".pem"}

SECRET_PATTERNS = (
    re.compile(r"(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*['\"][^'\"]{12,}['\"]"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----"),
)


def python_files() -> Iterable[Path]:
    for path in ROOT.rglob("*.py"):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        yield path


def text_files() -> Iterable[Path]:
    for path in ROOT.rglob("*"):
        if not path.is_file() or any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.name in SECRET_FILES or path.suffix.lower() in SECRET_SUFFIXES:
            continue
        if path.suffix.lower() in {
            ".db", ".db-wal", ".db-shm", ".pyc", ".pyo", ".png", ".jpg",
            ".jpeg", ".gif", ".zip", ".parquet", ".feather",
        }:
            continue
        try:
            if path.stat().st_size > 2_000_000:
                continue
            path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        yield path


def audit_syntax() -> Tuple[int, List[str]]:
    errors: List[str] = []
    files = list(python_files())
    for path in files:
        try:
            source = path.read_text(encoding="utf-8")
            compile(source, str(path), "exec")
        except SyntaxError as exc:
            errors.append(f"{path.relative_to(ROOT)}:{exc.lineno}: {exc.msg}")
        except (UnicodeDecodeError, OSError) as exc:
            errors.append(f"{path.relative_to(ROOT)}: {exc}")
    print(f"Python files checked: {len(files)}")
    print(f"Syntax errors: {len(errors)}")
    for error in errors:
        print(f"  [FAIL] {error}")
    return len(files), errors


def audit_bare_except() -> int:
    count = 0
    for path in python_files():
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError, OSError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler) and node.type is None:
                count += 1
    print(f"Bare except handlers: {count}")
    return count


def audit_secrets() -> List[str]:
    hits: List[str] = []
    for path in text_files():
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (UnicodeDecodeError, OSError):
            continue
        for line_number, line in enumerate(lines, start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if any(marker in stripped for marker in (
                "os.getenv", "os.environ", "getenv(", "YOUR_", "EXAMPLE",
                "<your", "REDACTED", "PLACEHOLDER", "input(",
            )):
                continue
            for pattern in SECRET_PATTERNS:
                if pattern.search(line):
                    hits.append(f"{path.relative_to(ROOT)}:{line_number}")
                    break
    print(f"Likely hardcoded credentials: {len(hits)}")
    for hit in hits:
        print(f"  [FAIL] {hit}")
    return hits


def audit_secret_hygiene() -> List[str]:
    problems: List[str] = []
    ignore_path = ROOT / ".gitignore"
    if not ignore_path.is_file():
        problems.append(".gitignore is missing")
    else:
        ignored = {
            line.strip()
            for line in ignore_path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")
        }
        for required in ("credentials.env", ".env", "*.key"):
            if required not in ignored:
                problems.append(f".gitignore does not ignore {required}")
    for name in SECRET_FILES:
        if (ROOT / name).is_file():
            print(f"Secret file present (contents not read): {name}")
    print(f"Secret hygiene problems: {len(problems)}")
    for problem in problems:
        print(f"  [FAIL] {problem}")
    return problems


def audit_database() -> List[str]:
    db_path = DB_PATH
    problems: List[str] = []
    if not db_path.is_file():
        print("data/tyre.db: not present (skipped)")
        return problems

    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
        quick = con.execute("PRAGMA quick_check").fetchone()[0]
        foreign = con.execute("PRAGMA foreign_key_check").fetchall()
        print(f"DB integrity_check: {integrity}")
        print(f"DB quick_check: {quick}")
        print(f"DB foreign_key_violations: {len(foreign)}")
        if integrity != "ok":
            problems.append("integrity_check failed")
        if quick != "ok":
            problems.append("quick_check failed")
        if foreign:
            problems.append(f"{len(foreign)} foreign-key violations")

        tables = [
            row[0]
            for row in con.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type='table' AND name LIKE 'fastf1_%' ORDER BY name"
            )
        ]
        for table in tables:
            count = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            print(f"  {table}: {count:,}")

        if "fastf1_sessions" in tables:
            duplicate_keys = con.execute(
                "SELECT session_key, COUNT(*) FROM fastf1_sessions "
                "GROUP BY session_key HAVING COUNT(*) > 1"
            ).fetchall()
            if duplicate_keys:
                problems.append(f"{len(duplicate_keys)} duplicate session keys")

            bad_metadata = con.execute(
                "SELECT COUNT(*) FROM fastf1_sessions "
                "WHERE event_name IS NULL OR typeof(event_name)='blob' "
                "OR event_name='Unknown'"
            ).fetchone()[0]
            print(f"  sessions_with_bad_metadata: {bad_metadata}")
            if bad_metadata:
                problems.append(f"{bad_metadata} sessions need metadata repair")

            for table in (
                "fastf1_laps", "fastf1_telemetry", "fastf1_stints",
                "fastf1_lap_telemetry_stats",
            ):
                if table not in tables:
                    continue
                orphan = con.execute(
                    f"SELECT COUNT(*) FROM {table} c "
                    "LEFT JOIN fastf1_sessions s ON s.session_key=c.session_key "
                    "WHERE s.session_key IS NULL"
                ).fetchone()[0]
                print(f"  orphan_rows_{table}: {orphan}")
                if orphan:
                    problems.append(f"{orphan} orphan rows in {table}")

        if "fastf1_fetch_log" in tables:
            running = con.execute(
                "SELECT COUNT(*) FROM fastf1_fetch_log WHERE status='running'"
            ).fetchone()[0]
            print(f"  stale_running_logs: {running}")
    finally:
        con.close()

    print(f"Database problems: {len(problems)}")
    for problem in problems:
        print(f"  [FAIL] {problem}")
    return problems


def main() -> int:
    print("=== Python syntax ===")
    _, syntax_errors = audit_syntax()
    print("\n=== Exception hygiene ===")
    audit_bare_except()
    print("\n=== Credential scan ===")
    secret_hits = audit_secrets()
    print("\n=== Secret-file hygiene ===")
    hygiene = audit_secret_hygiene()
    print("\n=== Database ===")
    db_problems = audit_database()

    failed = bool(syntax_errors or secret_hits or hygiene or db_problems)
    print("\nAUDIT:", "FAILED" if failed else "PASSED")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
