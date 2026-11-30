"""Independent solution validator for the Santa 2026 Elf Calculator.

Validates a submission CSV against all competition constraints and
recalculates the total instruction score.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

# Allow running both as a module and as a standalone script.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from interpreter.interpreter import (
    Puzzle,
    execute_program,
    parse_program,
    validate_program_structure,
    NUM_REGISTERS,
)

MAX_INSTRUCTIONS = 4096
MAX_PROGRAM_BYTES = 128 * 1024  # 128 KiB
EXPECTED_COLUMNS = ["id", "program"]
NUM_SCORED = 1000


@dataclass
class PuzzleResult:
    puzzle_id: str
    valid: bool = True
    error: Optional[str] = None
    num_instructions: int = 0
    num_unique_intermediates: int = 0
    register_utilization: int = 0
    targets_produced: int = 0
    num_targets: int = 0
    program_bytes: int = 0
    within_limits: bool = True


@dataclass
class ValidationReport:
    valid: bool
    total_instructions: int = 0
    num_rows: int = 0
    num_unique_ids: int = 0
    missing_ids: List[str] = field(default_factory=list)
    duplicate_ids: List[str] = field(default_factory=list)
    extra_ids: List[str] = field(default_factory=list)
    column_errors: List[str] = field(default_factory=list)
    puzzle_results: Dict[str, PuzzleResult] = field(default_factory=dict)
    invalid_puzzles: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)


def load_puzzles(path: str) -> Dict[str, Puzzle]:
    import pandas as pd

    df = pd.read_csv(path)
    puzzles: Dict[str, Puzzle] = {}
    for _, row in df.iterrows():
        p = Puzzle.from_row(row)
        puzzles[p.id] = p
    return puzzles


def validate_submission(
    submission_path: str,
    puzzles_path: str,
    expected_ids: Optional[List[str]] = None,
) -> ValidationReport:
    import pandas as pd

    report = ValidationReport(valid=True)
    puzzles = load_puzzles(puzzles_path)
    scored_ids = set(puzzles.keys())
    if expected_ids is not None:
        scored_ids = set(expected_ids)

    # --- Load submission ---
    try:
        sub = pd.read_csv(submission_path, dtype={"id": str, "program": str})
    except Exception as e:
        report.valid = False
        report.errors.append(f"could not read submission CSV: {e}")
        return report

    # Column check
    cols = list(sub.columns)
    if cols != EXPECTED_COLUMNS:
        report.column_errors.append(
            f"expected columns {EXPECTED_COLUMNS}, got {cols}"
        )
        report.valid = False

    report.num_rows = len(sub)
    ids = sub["id"].astype(str).tolist()
    report.num_unique_ids = len(set(ids))

    # Duplicate / missing / extra ID checks
    seen: Dict[str, int] = {}
    for i in ids:
        seen[i] = seen.get(i, 0) + 1
    dupes = sorted([k for k, v in seen.items() if v > 1])
    report.duplicate_ids = dupes
    if dupes:
        report.valid = False
        report.errors.append(f"duplicate IDs: {dupes}")

    present = set(ids)
    report.missing_ids = sorted(scored_ids - present)
    if report.missing_ids:
        report.valid = False
        report.errors.append(f"missing {len(report.missing_ids)} scored IDs")
    report.extra_ids = sorted(present - scored_ids)
    if report.extra_ids:
        report.valid = False
        report.errors.append(f"extra IDs not in scored set: {report.extra_ids[:10]}")

    # Row count check
    if report.num_rows != NUM_SCORED:
        report.valid = False
        report.errors.append(
            f"expected {NUM_SCORED} rows, got {report.num_rows}"
        )

    # --- Validate each puzzle ---
    total = 0
    for _, row in sub.iterrows():
        pid = str(row["id"])
        raw_program = row["program"]
        pres = PuzzleResult(puzzle_id=pid, num_targets=0)

        if pid not in puzzles:
            # extra / unknown id
            report.invalid_puzzles.append(pid)
            report.errors.append(f"{pid}: unknown puzzle id")
            report.valid = False
            pres.valid = False
            pres.error = "unknown puzzle id"
            report.puzzle_results[pid] = pres
            continue

        puzzle = puzzles[pid]
        pres.num_targets = len(puzzle.targets)

        # Program byte size (the cell size in the CSV)
        pres.program_bytes = len(raw_program.encode("utf-8"))
        if pres.program_bytes > MAX_PROGRAM_BYTES:
            report.valid = False
            pres.within_limits = False
            report.errors.append(
                f"{pid}: program cell {pres.program_bytes} bytes > {MAX_PROGRAM_BYTES}"
            )

        # Structural parse
        struct_err = validate_program_structure(raw_program)
        if struct_err:
            report.valid = False
            pres.valid = False
            pres.error = struct_err
            report.invalid_puzzles.append(pid)
            report.errors.append(f"{pid}: {struct_err}")
            report.puzzle_results[pid] = pres
            continue

        program = parse_program(raw_program)

        # Instruction count limit
        if len(program) > MAX_INSTRUCTIONS:
            report.valid = False
            pres.within_limits = False
            report.errors.append(
                f"{pid}: {len(program)} instructions > {MAX_INSTRUCTIONS}"
            )

        # Execute
        result = execute_program(puzzle, program)
        pres.num_instructions = result.num_instructions
        pres.num_unique_intermediates = result.num_unique_intermediates
        pres.register_utilization = result.register_utilization
        pres.targets_produced = len(result.targets_produced)

        if not result.valid:
            report.valid = False
            pres.valid = False
            pres.error = result.error
            report.invalid_puzzles.append(pid)
            report.errors.append(f"{pid}: {result.error}")

        total += result.num_instructions
        report.puzzle_results[pid] = pres

    report.total_instructions = total
    report.valid = report.valid and not report.invalid_puzzles
    return report


def print_report(report: ValidationReport, detailed: bool = False) -> None:
    print("=" * 60)
    print("VALIDATION REPORT")
    print("=" * 60)
    print(f"Overall valid: {report.valid}")
    print(f"Rows: {report.num_rows} (expected {NUM_SCORED})")
    print(f"Unique IDs: {report.num_unique_ids}")
    print(f"Total instructions (score): {report.total_instructions}")
    print(f"Missing IDs: {len(report.missing_ids)}")
    print(f"Duplicate IDs: {len(report.duplicate_ids)}")
    print(f"Extra IDs: {len(report.extra_ids)}")
    print(f"Invalid puzzles: {len(report.invalid_puzzles)}")
    if report.column_errors:
        print("Column errors:", report.column_errors)
    if report.errors:
        print("\n--- ERRORS (first 20) ---")
        for e in report.errors[:20]:
            print("  ", e)
    if detailed and report.invalid_puzzles:
        print("\n--- INVALID PUZZLES ---")
        for pid in report.invalid_puzzles[:30]:
            pres = report.puzzle_results[pid]
            print(f"  {pid}: valid={pres.valid} error={pres.error} "
                  f"instr={pres.num_instructions} targets={pres.targets_produced}/{pres.num_targets}")
    print("=" * 60)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python validator.py <submission.csv> <puzzles.csv> [--detailed]")
        sys.exit(1)
    detailed = "--detailed" in sys.argv
    rep = validate_submission(sys.argv[1], sys.argv[2])
    print_report(rep, detailed=detailed)
