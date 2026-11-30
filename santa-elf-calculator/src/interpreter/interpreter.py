"""Arithmetic program interpreter for the Santa 2026 Elf Calculator.

Execution model:
  * 48 registers, indexed 0..47.
  * Registers 0..(n-1) are pre-defined with the puzzle's starting_values.
  * All other registers are initially undefined and cannot be read until written.
  * Each instruction is [op, a, b, c] meaning reg[c] = reg[a] op reg[b].
  * op in {'+', '-', '*', '/'}.
  * Sources a, b must be defined registers. Destination c in 0..47.
  * All register values must be positive integers <= value_limit.
  * Division must be exact (reg[a] % reg[b] == 0) and yield a positive result.
  * Subtraction must yield a positive result (reg[a] > reg[b]).
  * A target is "generated" when some register holds that value after executing
    an instruction (initial starting values do NOT count as generated).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

OPERATORS = frozenset({"+", "-", "*", "/"})
NUM_REGISTERS = 48


class ProgramError(Exception):
    """Raised when a program violates the calculator constraints."""


@dataclass
class Instruction:
    op: str
    a: int
    b: int
    c: int

    @classmethod
    def from_raw(cls, raw) -> "Instruction":
        if not (isinstance(raw, (list, tuple)) and len(raw) == 4):
            raise ProgramError(f"instruction must have 4 elements, got {raw!r}")
        op, a, b, c = raw
        if op not in OPERATORS:
            raise ProgramError(f"illegal operator {op!r}")
        if not all(isinstance(x, int) and not isinstance(x, bool) for x in (a, b, c)):
            raise ProgramError(f"register indices must be ints, got {raw!r}")
        return cls(op=op, a=int(a), b=int(b), c=int(c))

    def to_raw(self) -> List:
        return [self.op, self.a, self.b, self.c]


@dataclass
class Puzzle:
    id: str
    starting_values: List[int]
    targets: List[int]
    value_limit: int
    registers: int = NUM_REGISTERS

    @classmethod
    def from_row(cls, row) -> "Puzzle":
        return cls(
            id=str(row["id"]),
            starting_values=[int(x) for x in json.loads(row["starting_values"])],
            targets=[int(x) for x in json.loads(row["targets"])],
            value_limit=int(row["value_limit"]),
            registers=int(row.get("registers", NUM_REGISTERS)),
        )

    @property
    def num_starting(self) -> int:
        return len(self.starting_values)

    @property
    def target_set(self) -> set:
        return set(self.targets)


@dataclass
class StepRecord:
    pc: int
    op: str
    a: int
    b: int
    c: int
    value: int


@dataclass
class ExecutionResult:
    valid: bool
    error: Optional[str] = None
    steps: List[StepRecord] = field(default_factory=list)
    final_registers: List[Optional[int]] = field(default_factory=list)
    produced_values: List[int] = field(default_factory=list)  # value written at each step
    targets_produced: set = field(default_factory=set)
    num_instructions: int = 0
    num_unique_intermediates: int = 0
    register_utilization: int = 0  # count of distinct registers written


def execute_program(
    puzzle: Puzzle,
    program: Sequence,
    track_steps: bool = True,
) -> ExecutionResult:
    """Execute a program and return an ExecutionResult.

    If the program is invalid, valid=False and error describes the violation.
    """
    nreg = puzzle.registers
    if len(puzzle.starting_values) > nreg:
        return ExecutionResult(
            valid=False,
            error=f"starting_values ({len(puzzle.starting_values)}) exceed registers ({nreg})",
        )

    registers: List[Optional[int]] = [None] * nreg
    for i, v in enumerate(puzzle.starting_values):
        registers[i] = v

    defined = set(range(puzzle.num_starting))
    target_set = puzzle.target_set
    value_limit = puzzle.value_limit

    steps: List[StepRecord] = []
    produced: List[int] = []
    targets_produced: set = set()
    written_regs: set = set()

    # Initial starting values do not count as "generated" targets.
    # (Targets are produced by instructions only.)

    for pc, raw in enumerate(program):
        try:
            instr = Instruction.from_raw(raw)
        except ProgramError as e:
            return ExecutionResult(valid=False, error=f"pc={pc}: {e}")

        op, a, b, c = instr.op, instr.a, instr.b, instr.c

        # Register index bounds
        for name, idx in (("a", a), ("b", b), ("c", c)):
            if not (0 <= idx < nreg):
                return ExecutionResult(
                    valid=False,
                    error=f"pc={pc}: register index {idx} out of range [0,{nreg})",
                )

        # Sources must be defined
        if a not in defined:
            return ExecutionResult(
                valid=False, error=f"pc={pc}: source register {a} is undefined"
            )
        if b not in defined:
            return ExecutionResult(
                valid=False, error=f"pc={pc}: source register {b} is undefined"
            )

        va = registers[a]
        vb = registers[b]
        assert va is not None and vb is not None

        # Compute
        if op == "+":
            res = va + vb
        elif op == "-":
            res = va - vb
        elif op == "*":
            res = va * vb
        else:  # "/"
            if vb == 0:
                return ExecutionResult(
                    valid=False, error=f"pc={pc}: division by zero"
                )
            if va % vb != 0:
                return ExecutionResult(
                    valid=False, error=f"pc={pc}: inexact division {va}/{vb}"
                )
            res = va // vb

        # Result constraints
        if not isinstance(res, int) or res <= 0:
            return ExecutionResult(
                valid=False, error=f"pc={pc}: result {res} is not a positive integer"
            )
        if res > value_limit:
            return ExecutionResult(
                valid=False,
                error=f"pc={pc}: result {res} exceeds value_limit {value_limit}",
            )

        registers[c] = res
        defined.add(c)
        written_regs.add(c)

        if track_steps:
            steps.append(
                StepRecord(pc=pc, op=op, a=a, b=b, c=c, value=res)
            )
        produced.append(res)
        if res in target_set:
            targets_produced.add(res)

    all_targets = set(puzzle.targets)
    all_produced = set(produced)
    missing = all_targets - targets_produced

    return ExecutionResult(
        valid=(len(missing) == 0),
        error=None if not missing else f"targets not produced: {sorted(missing)}",
        steps=steps,
        final_registers=registers,
        produced_values=produced,
        targets_produced=targets_produced,
        num_instructions=len(program),
        num_unique_intermediates=len(all_produced),
        register_utilization=len(written_regs),
    )


def parse_program(raw) -> List:
    """Parse a program from a JSON string or a Python list."""
    if isinstance(raw, str):
        return json.loads(raw)
    return list(raw)


def validate_program_structure(program: Sequence) -> Optional[str]:
    """Lightweight structural validation without executing."""
    try:
        prog = parse_program(program)
    except Exception as e:
        return f"program does not parse as JSON: {e}"
    if not isinstance(prog, list):
        return "program is not a JSON array"
    for i, raw in enumerate(prog):
        try:
            Instruction.from_raw(raw)
        except ProgramError as e:
            return f"instruction {i}: {e}"
    return None


if __name__ == "__main__":
    import sys

    # Quick smoke test
    p = Puzzle(id="t1", starting_values=[4, 22], targets=[8, 44], value_limit=100)
    prog = [["+", 0, 1, 2], ["*", 0, 1, 3]]
    r = execute_program(p, prog)
    print("valid:", r.valid, "instr:", r.num_instructions, "targets:", r.targets_produced)
    print("steps:", [(s.pc, s.op, s.a, s.b, s.c, s.value) for s in r.steps])
