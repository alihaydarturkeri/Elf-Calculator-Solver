"""Elf Calculator solver in Python (simplified version of solver.cpp).

Main idea: write a target T as T = x*q + r or T = x*q - r, where x, q and r are
numbers that are already in a register or only one or two operations away.

    A0 = values in registers
    A1 = values one operation away
    A2 = values two operations away

Usage: python3 solver.py BASE.csv OUT.csv SECONDS_PER_PUZZLE WORKERS [EVERY_NTH]
Only valid and shorter programs replace the ones in BASE.csv.
"""
import csv
import json
import math
import random
import sys
import time
from multiprocessing import Pool

import numpy as np

from tools import is_valid, load_puzzles, load_submission

REGISTERS = 48
BITS_PER_STEP = 6.5  # rough number of bits one instruction removes from a target


def combine(a, b, limit):
    """All legal results of one operation on a and b."""
    results = []
    if a + b <= limit:
        results.append(("+", a, b, a + b))
    if a != b:
        results.append(("-", max(a, b), min(a, b), abs(a - b)))
    if a * b <= limit:
        results.append(("*", a, b, a * b))
    if a % b == 0:
        results.append(("/", a, b, a // b))
    elif b % a == 0:
        results.append(("/", b, a, b // a))
    return results


def contains(sorted_values, queries):
    """For every query, tell whether it is in the sorted array."""
    if len(sorted_values) == 0:
        return np.zeros(len(queries), dtype=bool)
    positions = np.searchsorted(sorted_values, queries)
    positions[positions == len(sorted_values)] = 0
    return sorted_values[positions] == queries


class Search:
    """Finds short ways to build a number from the current register values."""

    def __init__(self, registers, limit, deadline):
        self.limit = limit
        self.deadline = deadline
        self.recipe = {}  # value in A1 -> operation that makes it
        known = set(registers)
        for i, a in enumerate(registers):
            for b in registers[i:]:
                for step in combine(a, b, limit):
                    if step[3] not in known:
                        self.recipe.setdefault(step[3], step)
        self.registers = known
        a0 = np.array(sorted(known), dtype=np.int64)
        a1 = np.array(sorted(self.recipe), dtype=np.int64)
        self.sets = [a0, a1, self.two_steps_away(a0, a1)]

    def two_steps_away(self, a0, a1):
        parts = []
        for b in a0.tolist():
            parts.append(a1[a1 <= self.limit - b] + b)
            parts.append(np.abs(a1 - b))
            parts.append(a1[a1 <= self.limit // b] * b)
            parts.append(a1[a1 % b == 0] // b)
        values = np.unique(np.concatenate(parts)) if parts else a0[:0]
        values = values[values > 0]
        return values[~contains(a0, values) & ~contains(a1, values)]

    def build(self, value):
        """Operations that create a value from A0, A1 or A2."""
        if value in self.registers:
            return []
        if value in self.recipe:
            return [self.recipe[value]]
        # A2: find a register b and a value a in A1 that give this value.
        for b in self.registers:
            for a in (value - b, value + b, b - value, value * b):
                if a in self.recipe:
                    for step in combine(a, b, self.limit):
                        if step[3] == value:
                            return [self.recipe[a], step]
            if value % b == 0 and value // b in self.recipe:
                a = value // b
                return [self.recipe[a], ("*", a, b, value)]
        raise ValueError(f"{value} is not reachable")

    def join(self, op, a, b, result):
        return self.build(a) + self.build(b) + [(op, a, b, result)]

    def search_pair(self, t, i, j):
        """T = a op b, with a in Ai and b in Aj."""
        a, other = self.sets[i], self.sets[j]
        below, above = a[a < t], a[a > t]
        divisors = a[t % a == 0]
        # (operation, left operand, right operand, operand that must be in Aj)
        for op, left, right, wanted in (
            ("+", below, t - below, t - below),
            ("-", above, above - t, above - t),
            ("-", t + a, a, t + a),
            ("*", divisors, t // divisors, t // divisors),
        ):
            hits = np.flatnonzero(contains(other, wanted))
            if len(hits):
                h = random.choice(hits.tolist())
                return self.join(op, int(left[h]), int(right[h]), t)
        return None

    def search_division(self, t, i, j, k, window):
        """T = x*q + r or T = x*q - r. Only |r| <= T/window is tried."""
        quotients, remainders = self.sets[j], self.sets[k]
        low, high = t - t // window, min(self.limit, t + t // window)
        for x in np.random.permutation(self.sets[i]).tolist():
            if x < 2 or x > high:
                continue
            if time.time() > self.deadline:
                return None
            first, last = np.searchsorted(quotients, [-(-low // x), high // x + 1])
            q = quotients[first:last]
            if len(q) == 0:
                continue
            r = np.abs(t - x * q)
            hits = np.flatnonzero((r == 0) | contains(remainders, r))
            if len(hits):
                h = hits[0]
                return self.division_plan(t, x, int(q[h]), [])
        return None

    def division_plan(self, t, x, q, remainder_plan):
        """Steps for T = x*q +- r. The remainder is built by remainder_plan or directly."""
        product = x * q
        plan = self.join("*", x, q, product) if x > 1 else self.build(q)
        r = abs(t - product)
        if r == 0:
            return plan
        plan = plan + (remainder_plan or self.build(r))
        return plan + [("+" if product < t else "-", product, r, t)]

    def find(self, t, cost):
        """Look for a plan with about `cost` operations."""
        if cost == 0:
            return [] if t in self.registers else None
        if cost == 1:
            return [self.recipe[t]] if t in self.recipe else None
        if cost == 2:
            return self.build(t) if contains(self.sets[2], np.array([t]))[0] else None
        if cost == 3:
            return self.search_pair(t, 0, 2) or self.search_pair(t, 1, 1)
        if cost == 4:
            return self.search_pair(t, 1, 2) or self.search_division(t, 0, 1, 1, 1)
        return self.search_division(t, 0, 1, 2, 2) or self.search_division(t, 0, 2, 1, 4)

    def reduce(self, t, depth=0):
        """No short form exists: subtract the closest x*q and solve the remainder."""
        candidates = []
        for i in (0, 1):
            x = np.concatenate([[1], self.sets[i]]) if i == 0 else self.sets[i]
            x = x[x <= t]
            for j in (1, 2):
                quotients = self.sets[j]
                if len(x) == 0 or len(quotients) == 0:
                    continue
                position = np.searchsorted(quotients, t // x)
                for shift in (-2, -1, 0, 1):
                    q = quotients[np.clip(position + shift, 0, len(quotients) - 1)]
                    legal = q <= self.limit // x
                    r = np.abs(t - x[legal] * q[legal])
                    score = i + j + 2 + np.log2(r + 1.0) / BITS_PER_STEP
                    for h in np.argsort(score)[:20].tolist():
                        if 0 < r[h] < t:
                            candidates.append((float(score[h]), int(r[h]), int(x[legal][h]), int(q[legal][h])))
        candidates = sorted(set(candidates))
        best = None
        for cost in range(5):
            for _, r, x, q in candidates[: (60, 60, 60, 25, 4)[cost] if depth == 0 else 5]:
                if time.time() > self.deadline:
                    return best
                plan = self.find(r, cost)
                if plan is not None:
                    full = self.division_plan(t, x, q, plan)
                    if best is None or len(full) < len(best):
                        best = full
            if best:
                return best
        if depth < 10:
            for _, r, x, q in candidates[: 3 if depth == 0 else 1]:
                plan = self.reduce(r, depth + 1)
                if plan:
                    return self.division_plan(t, x, q, plan)
        return None


class Machine:
    """The 48 registers and the program written so far."""

    def __init__(self, starts, targets, limit):
        self.values = list(starts)
        self.last_used = [0] * len(starts)
        self.remaining = set(targets) - set(starts)
        self.limit = limit
        self.program = []
        self.noise = random.uniform(5, 60)

    def choose_register(self, needed):
        """Use an empty register, or replace one that was not used for a long time."""
        if len(self.values) < REGISTERS:
            self.values.append(None)
            self.last_used.append(0)
            return len(self.values) - 1
        free = [i for i, v in enumerate(self.values) if v not in needed]
        return min(free, key=self.keep_score)

    def keep_score(self, i):
        value = self.values[i]
        # Hub values divide remaining targets, so they are worth keeping.
        hubs = sum(t % value == 0 for t in self.remaining) if value >= 16 else 0
        return self.last_used[i] + random.uniform(0, self.noise) + 3 * hubs * math.log2(value)

    def run(self, plan):
        for n, (op, a, b, result) in enumerate(plan):
            if result in self.values:
                continue
            src1, src2 = self.values.index(a), self.values.index(b)
            needed = {v for step in plan[n + 1 :] for v in step[1:3]}
            dst = self.choose_register(needed)
            self.program.append([op, src1, src2, dst])
            self.values[dst] = result
            for i in (src1, src2, dst):
                self.last_used[i] = len(self.program)
            self.remaining.discard(result)

    def grow(self, top):
        """Multiply two registers when the values are still too small."""
        for _ in range(50):
            a = random.choice(sorted(self.values)[-4:])
            b = random.choice(self.values)
            if a * b <= top and a * b not in self.values:
                self.run([("*", a, b, a * b)])
                return True
        return False


def attempt(starts, targets, limit, bound, deadline):
    """Build all targets once. Returns a program shorter than bound, or None."""
    machine = Machine(starts, targets, limit)
    top = max(targets)
    if bound >= 30 and limit >= 7 and random.random() < 0.5:
        v = starts[0]
        machine.run([("/", v, v, 1), ("+", 1, 1, 2), ("+", 2, 1, 3), ("+", 3, 2, 5), ("+", 5, 2, 7)])
    while machine.remaining:
        if len(machine.program) + len(machine.remaining) >= bound or time.time() > deadline:
            return None
        search = Search(machine.values, limit, deadline)
        targets_left = sorted(machine.remaining)
        largest = max(int(s[-1]) for s in search.sets if len(s))
        if largest**2 < targets_left[0] and machine.grow(top):
            continue
        if random.random() < 0.5:
            random.shuffle(targets_left)
        # Easiest target first: try every target at cost 1, then cost 2, ...
        plan = None
        for cost in range(1, 6):
            # Large targets almost never have a 5-step form, so skip them there.
            choices = [t for t in targets_left if cost < 5 or t < 2**38]
            plan = next((p for p in (search.find(t, cost) for t in choices) if p), None)
            if plan or time.time() > deadline:
                break
        if not plan:
            plans = [search.reduce(t) for t in targets_left[:2]]
            plan = min((p for p in plans if p), key=len, default=None)
        if plan:
            machine.run(plan)
        elif not machine.grow(top):
            return None
    return machine.program if len(machine.program) < bound else None


def solve(job):
    """Repeat attempts until the time is over and keep the shortest program."""
    pid, starts, targets, limit, old_program, seconds = job
    random.seed(pid)
    np.random.seed(random.randrange(2**32))
    best = old_program
    deadline = time.time() + seconds
    while time.time() < deadline:
        program = attempt(starts, targets, limit, len(best), deadline)
        if program and is_valid(starts, targets, limit, program):
            best = program
    return pid, best


def main():
    base, out, seconds, workers = sys.argv[1], sys.argv[2], float(sys.argv[3]), int(sys.argv[4])
    step = int(sys.argv[5]) if len(sys.argv) > 5 else 1
    programs = load_submission(base)
    before = sum(map(len, programs.values()))
    jobs = [(*puzzle, programs[puzzle[0]], seconds) for puzzle in load_puzzles()[::step]]
    with Pool(workers) as pool:
        for done, (pid, program) in enumerate(pool.imap_unordered(solve, jobs), 1):
            if len(program) < len(programs[pid]):
                print(f"{pid}: {len(programs[pid])} -> {len(program)}", flush=True)
                programs[pid] = program
            if done % 50 == 0:
                print(f"{done}/{len(jobs)} puzzles", flush=True)
    print(f"steps {before} -> {sum(map(len, programs.values()))}")
    with open(out, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "program"])
        writer.writerows([pid, json.dumps(program)] for pid, program in programs.items())


if __name__ == "__main__":
    main()
