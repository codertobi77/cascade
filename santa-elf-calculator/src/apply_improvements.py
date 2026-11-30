#!/usr/bin/env python3
import csv, json, sys

sys.path.insert(0, "/workspace/cascade/santa-elf-calculator/src")
from interpreter.interpreter import Puzzle, execute_program

# Load ozertuu programs
ozertuu = {}
with open("/tmp/ozertuu/best_programs.csv") as f:
    for row in csv.DictReader(f):
        try:
            ozertuu[row["id"]] = json.loads(row["program"].replace('""', '"'))
        except:
            pass

# Load asterios programs
asterios = {}
with open("/tmp/asterios/best_programs.csv") as f:
    for row in csv.DictReader(f):
        try:
            asterios[row["id"]] = json.loads(row["program"].replace('""', '"'))
        except:
            pass

# Load baseline
baseline = {}
with open("/workspace/cascade/santa-elf-calculator/submissions/candidates/best_programs_fixed.csv") as f:
    for row in csv.DictReader(f):
        baseline[row["id"]] = json.loads(row["program"])

# Load puzzles
puzzles = {}
with open("/workspace/cascade/santa-elf-calculator/data/original/puzzles.csv") as f:
    for row in csv.DictReader(f):
        puzzles[row["id"]] = row

# Apply improvements
for source_name, source in [("ozertuu", ozertuu), ("asterios", asterios)]:
    for pid in list(baseline.keys()):
        if pid not in source:
            continue
        if len(source[pid]) >= len(baseline[pid]):
            continue
        row = puzzles[pid]
        puzzle = Puzzle(pid, json.loads(row["starting_values"]), json.loads(row["targets"]),
                       int(row["value_limit"]), int(row["registers"]))
        result = execute_program(puzzle, source[pid])
        if result.valid and len(result.targets_produced) == len(puzzle.targets):
            old_len = len(baseline[pid])
            baseline[pid] = source[pid]
            print("Applied " + source_name + " improvement: " + pid + " (" + str(len(source[pid])) + " vs " + str(old_len) + ")")

# Calculate new total
new_total = sum(len(p) for p in baseline.values())
print("")
print("New total: " + str(new_total) + " (was 125290, saved " + str(125290 - new_total) + ")")

# Write submission
with open("/workspace/cascade/santa-elf-calculator/submissions/candidates/best_programs_improved.csv", "w", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["id", "program"])
    for pid in sorted(baseline.keys()):
        writer.writerow([pid, json.dumps(baseline[pid])])

print("Saved to best_programs_improved.csv")