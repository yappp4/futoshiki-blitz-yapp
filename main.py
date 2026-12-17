#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Futoshiki Blitz solver: fastest inequality grid solver.

Reads a batch of Futoshiki puzzles and writes each solved grid.
Each puzzle is an N x N Latin square (values 1..N once per row and
column) subject to strict inequality constraints between cells.

Approach: candidate bitmasks per cell, constraint propagation
(singleton elimination over row/column peers, hidden singles in
every unit, and inequality bound pruning a < b  =>  a <= max(b)-1
and b >= min(a)+1, iterated to a fixpoint), then depth-first search
branching on the minimum-remaining-values cell.  N <= 8 and at most
32 puzzles per batch, so propagation does almost all of the work
and search nodes stay in the single digits on well-posed inputs.
"""

import os
import sys
from pathlib import Path


def build_topology(n, inequalities):
    """Precompute peers, units and inequality adjacency for size n."""
    cells = n * n
    peers = [[] for _ in range(cells)]
    units = []
    for r in range(n):
        units.append([r * n + c for c in range(n)])
    for c in range(n):
        units.append([r * n + c for r in range(n)])
    for unit in units:
        for cell in unit:
            for other in unit:
                if other != cell and other not in peers[cell]:
                    peers[cell].append(other)
    less_than = [[] for _ in range(cells)]   # cells this cell is < 
    greater_than = [[] for _ in range(cells)]  # cells this cell is >
    for r1, c1, r2, c2 in inequalities:
        a = r1 * n + c1
        b = r2 * n + c2
        less_than[a].append(b)
        greater_than[b].append(a)
    return peers, units, less_than, greater_than


def lowest_value(mask):
    """Smallest value v (1-based) whose bit is set in mask."""
    return (mask & -mask).bit_length() - 1


def highest_value(mask):
    """Largest value v (1-based) whose bit is set in mask."""
    return mask.bit_length() - 1


def propagate(cand, n, peers, units, less_than, greater_than):
    """Prune candidate masks to a fixpoint; False if contradiction.

    cand[i] is a bitmask with bit v set when value v is still
    possible in cell i.  Three rules repeat until nothing changes:
    a solved cell removes its value from every row/column peer;
    a value that fits in exactly one cell of a unit is placed
    there (hidden single); and for a < b, a keeps only values
    below max(b) while b keeps only values above min(a).
    """
    full = (1 << (n + 1)) - 2  # bits 1..n
    changed = True
    while changed:
        changed = False
        # Singleton elimination over peers.
        for cell, mask in enumerate(cand):
            if mask == 0:
                return False
            if mask & (mask - 1) == 0:
                for peer in peers[cell]:
                    if cand[peer] & mask:
                        cand[peer] &= ~mask
                        if cand[peer] == 0:
                            return False
                        changed = True
        # Hidden singles inside each row and column.
        for unit in units:
            placed = 0
            for cell in unit:
                mask = cand[cell]
                if mask & (mask - 1) == 0:
                    placed |= mask
            for v in range(1, n + 1):
                bit = 1 << v
                if placed & bit:
                    continue
                spot = -1
                count = 0
                for cell in unit:
                    if cand[cell] & bit:
                        spot = cell
                        count += 1
                        if count > 1:
                            break
                if count == 0:
                    return False
                if count == 1 and cand[spot] != bit:
                    cand[spot] = bit
                    changed = True
        # Inequality bound pruning, both directions.
        for cell in range(n * n):
            mask = cand[cell]
            for bigger in less_than[cell]:
                limit = highest_value(cand[bigger])
                keep = (1 << limit) - 2  # values 1..limit-1
                new = mask & keep
                if new != mask:
                    if new == 0:
                        return False
                    cand[cell] = mask = new
                    changed = True
            for smaller in greater_than[cell]:
                floor = lowest_value(cand[smaller])
                keep = full & ~((1 << (floor + 1)) - 2)  # values > floor
                new = mask & keep
                if new != mask:
                    if new == 0:
                        return False
                    cand[cell] = mask = new
                    changed = True
    return True


def search(cand, n, peers, units, less_than, greater_than):
    """Depth-first search with MRV branching; returns masks or None."""
    if not propagate(cand, n, peers, units, less_than, greater_than):
        return None
    # Pick the unsolved cell with fewest candidates (MRV); ties go
    # to the cell touching the most inequality constraints, which
    # prunes its neighbours hardest when assigned.
    best = -1
    best_size = n + 1
    best_degree = -1
    for cell, mask in enumerate(cand):
        size = mask.bit_count()
        if size > 1:
            degree = len(less_than[cell]) + len(greater_than[cell])
            if size < best_size or (size == best_size and degree > best_degree):
                best = cell
                best_size = size
                best_degree = degree
                if size == 2 and degree >= 4:
                    break
    if best == -1:
        return cand  # every cell solved
    mask = cand[best]
    while mask:
        bit = mask & -mask
        mask ^= bit
        trial = cand[:]
        trial[best] = bit
        solved = search(trial, n, peers, units, less_than, greater_than)
        if solved is not None:
            return solved
    return None


def solve_batch(text):
    """Solve one batch: T puzzles in, solved grids out as text.

    Input layout: first integer T, then per puzzle 'N K', N rows of
    N integers (0 = empty, 1..N = given), then K inequality lines
    'r1 c1 r2 c2' (0-indexed) meaning grid[r1][c1] < grid[r2][c2].
    Output: per puzzle, N lines of space-separated integers.
    Parsing walks one flat integer stream, so any whitespace layout
    the grader uses (extra blank lines included) is accepted.
    """
    numbers = list(map(int, text.split()))
    if not numbers:
        return ""
    pos = 0
    total = numbers[pos]
    pos += 1
    out_lines = []
    for _ in range(total):
        n = numbers[pos]
        k = numbers[pos + 1]
        pos += 2
        givens = numbers[pos:pos + n * n]
        pos += n * n
        inequalities = []
        for _ in range(k):
            inequalities.append(tuple(numbers[pos:pos + 4]))
            pos += 4
        peers, units, less_than, greater_than = build_topology(n, inequalities)
        full = (1 << (n + 1)) - 2
        cand = [full] * (n * n)
        for cell, value in enumerate(givens):
            if value:
                cand[cell] = 1 << value
        solved = search(cand, n, peers, units, less_than, greater_than)
        if solved is None:
            # The bounty guarantees a unique solution; emit the
            # givens rather than crash if input ever disagrees.
            grid = givens
        else:
            grid = [lowest_value(mask) for mask in solved]
        for r in range(n):
            row = grid[r * n:(r + 1) * n]
            out_lines.append(" ".join(map(str, row)))
    return "\n".join(out_lines) + ("\n" if out_lines else "")


def run_directory(input_dir, output_dir):
    """Solve every *.in file in input_dir into output_dir/*.out."""
    output_dir.mkdir(parents=True, exist_ok=True)
    for in_path in sorted(input_dir.glob("*.in")):
        result = solve_batch(in_path.read_text())
        out_path = output_dir / (in_path.stem + ".out")
        out_path.write_text(result)
        # Output files must be readable by the collecting user.
        # Never chmod the output directory itself: the grader owns
        # it and chmod there raises EPERM for our uid.
        os.chmod(out_path, 0o644)


def main():
    """Pick the I/O mode the grader set up, in priority order.

    1. MAKEFUN_INPUT_DIR / MAKEFUN_OUTPUT_DIR environment pair.
    2. A populated /input directory, answers into /output.
    3. Plain stdin -> stdout (the public sample shape).
    Paths resolve from the environment or fixed grader locations,
    never from the current working directory.
    """
    env_in = os.environ.get("MAKEFUN_INPUT_DIR")
    env_out = os.environ.get("MAKEFUN_OUTPUT_DIR")
    if env_in and env_out:
        run_directory(Path(env_in), Path(env_out))
        return
    fixed_in = Path("/input")
    if fixed_in.is_dir() and any(fixed_in.glob("*.in")):
        run_directory(fixed_in, Path("/output"))
        return
    sys.stdout.write(solve_batch(sys.stdin.read()))


if __name__ == "__main__":
    main()
