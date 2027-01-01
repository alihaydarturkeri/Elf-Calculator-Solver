"""Prepare solver input and merge verified results into a submission.

python3 tools.py prepare BASE.csv OUT.txt [every_nth]
python3 tools.py merge   BASE.csv RESULTS.txt OUT.csv
"""
import csv
import json
import sys
from pathlib import Path

PUZZLES = Path(__file__).resolve().parent.parent / "puzzles.csv"
REGISTERS = 48


def load_puzzles():
    with open(PUZZLES) as f:
        return [
            (r["id"], json.loads(r["starting_values"]), json.loads(r["targets"]), int(r["value_limit"]))
            for r in csv.DictReader(f)
        ]


def load_submission(path):
    csv.field_size_limit(10**9)
    with open(path) as f:
        return {r["id"]: json.loads(r["program"]) for r in csv.DictReader(f)}


def is_valid(starts, targets, limit, program):
    """Run the program independently of the solver and check every rule."""
    regs = [None] * REGISTERS
    regs[: len(starts)] = starts
    missing = set(targets) - set(starts)
    for op, a, b, dst in program:
        if not all(0 <= i < REGISTERS for i in (a, b, dst)):
            return False
        x, y = regs[a], regs[b]
        if x is None or y is None:
            return False
        if op == "+":
            result = x + y
        elif op == "-":
            result = x - y
        elif op == "*":
            result = x * y
        elif op == "/" and x % y == 0:
            result = x // y
        else:
            return False
        if not 1 <= result <= limit:
            return False
        regs[dst] = result
        missing.discard(result)
    return not missing


def prepare(base, out, step=1):
    programs = load_submission(base)
    with open(out, "w") as f:
        for pid, starts, targets, limit in load_puzzles()[:: int(step)]:
            print(pid, limit, len(programs[pid]), len(starts), *starts, len(targets), *targets, file=f)


def merge(base, results, out):
    programs = load_submission(base)
    puzzles = {p[0]: p[1:] for p in load_puzzles()}
    before = sum(map(len, programs.values()))
    rejected = 0
    with open(results) as f:
        for line in f:
            pid, _, *rest = line.split()
            program = [[rest[i], *map(int, rest[i + 1 : i + 4])] for i in range(0, len(rest), 4)]
            if not is_valid(*puzzles[pid], program):
                rejected += 1
            elif len(program) < len(programs[pid]):
                programs[pid] = program
    invalid = [pid for pid in puzzles if not is_valid(*puzzles[pid], programs[pid])]
    print(f"steps {before} -> {sum(map(len, programs.values()))}, rejected {rejected}, invalid {len(invalid)}")
    if invalid:
        sys.exit("Not written: some programs are invalid")
    with open(out, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "program"])
        for pid in puzzles:
            writer.writerow([pid, json.dumps(programs[pid])])


if __name__ == "__main__":
    {"prepare": prepare, "merge": merge}[sys.argv[1]](*sys.argv[2:])
