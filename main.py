#!/usr/bin/env python3
"""Fast exact Kakuro solver (Python standard library only).

Reads a batch of Kakuro puzzles and writes the solved grids in the same
layout.  In grading the batch is the only file in /input (or
$MAKEFUN_INPUT_DIR) and the answer goes to the matching .out file in
/output (or $MAKEFUN_OUTPUT_DIR); with neither directory present it
falls back to stdin/stdout for interactive reuse.

Format: puzzles separated by one empty line; a puzzle is R rows of C
cells separated by one space.  A cell is '.' (blank) or a clue 'D\\A'
where D is the down-run sum and A the across-run sum, either side
possibly empty ('\\' alone is a cell with no clue).

Algorithm: precomputed digit-combination tables for every run
length/sum, bitmask domains, constraint propagation over runs
(combination filtering, domain narrowing, must-digit placement) with
a FIFO work queue seeded with the fewest-combination runs first, and
MRV backtracking when propagation stalls.  Each run's surviving
combinations are cached in the search state and only ever shrink
along a branch, so re-examining a run is cheap.  Parsing works on
bytes in one segment-tracking pass (clue tokens are cached), solved
grids are produced by patching the input bytes, and exact duplicate
puzzles in a batch are solved once.
"""

import os
import sys
from itertools import combinations

# COMBOS[length][total] = tuple of digit bitmasks (bit d set <=> digit d)
# UNION[length][total]  = bitmask of digits appearing in any combination
COMBOS = [[()] * 46 for _ in range(10)]
UNION = [[0] * 46 for _ in range(10)]
for _length in range(2, 10):
    _by_sum = {}
    for _digits in combinations(range(1, 10), _length):
        _mask = 0
        for _d in _digits:
            _mask |= 1 << _d
        _total = sum(_digits)
        _by_sum.setdefault(_total, []).append(_mask)
        UNION[_length][_total] |= _mask
    for _total, _masks in _by_sum.items():
        COMBOS[_length][_total] = tuple(_masks)

POPCOUNT = [bin(i).count("1") for i in range(1024)]
FULL = 0b1111111110  # bits 1..9
_DIGIT_BYTES = b"0123456789"
_CLUE_CACHE = {}


def _parse(data):
    """Parse one puzzle (bytes) into solver state.

    Returns (domains, run_cells, run_combos, cell_runs, queue):
    domains is a list of digit bitmasks per blank; run_cells and
    run_combos are parallel lists per run (run ids are assigned in
    clue order, across before down, as in the original solver);
    cell_runs is flat [across0, down0, across1, down1, ...] run ids
    (or -1); queue holds every run id ordered by ascending initial
    combination count.  Raises ValueError on an impossible run.
    """
    lines = data.split(b"\n")
    n_cols = lines[0].count(b" ") + 1 if lines[0] else 0
    domains = []
    cell_runs = []
    run_cells = []
    run_combos = []
    domains_append = domains.append
    cell_runs_append = cell_runs.append
    run_cells_append = run_cells.append
    run_combos_append = run_combos.append
    clue_get = _CLUE_CACHE.get
    combos_table = COMBOS
    union_table = UNION
    next_cell = 0
    next_run_id = 0
    buckets = [[] for _ in range(13)]
    down_cells = [[] for _ in range(n_cols)]
    down_sums = [-1] * n_cols
    down_run_ids = [-1] * n_cols

    for line in lines:
        across_cells = []
        across_sum = -1
        across_run_id = -1
        c = 0
        for token in line.split(b" "):
            if token == b".":
                cell = next_cell
                next_cell += 1
                domains_append(FULL)
                cell_runs_append(-1)
                cell_runs_append(-1)
                if across_sum >= 0:
                    across_cells.append(cell)
                if down_sums[c] >= 0:
                    down_cells[c].append(cell)
            else:
                # A clue (or blocker) ends the across segment on this
                # row and the down segment in this column.
                if across_sum >= 0:
                    cells = across_cells
                    n = len(cells)
                    total = across_sum
                    combos = combos_table[n][total] if 2 <= n <= 9 and total < 46 else ()
                    if not combos:
                        raise ValueError("impossible run")
                    run_id = across_run_id
                    run_cells[run_id] = tuple(cells)
                    run_combos[run_id] = combos
                    buckets[len(combos)].append(run_id)
                    union = union_table[n][total]
                    for cell in cells:
                        cell_runs[cell + cell] = run_id
                        domains[cell] &= union
                    across_cells = []
                    across_sum = -1
                    across_run_id = -1
                if down_sums[c] >= 0:
                    cells = down_cells[c]
                    n = len(cells)
                    total = down_sums[c]
                    combos = combos_table[n][total] if 2 <= n <= 9 and total < 46 else ()
                    if not combos:
                        raise ValueError("impossible run")
                    run_id = down_run_ids[c]
                    run_cells[run_id] = tuple(cells)
                    run_combos[run_id] = combos
                    buckets[len(combos)].append(run_id)
                    union = union_table[n][total]
                    for cell in cells:
                        cell_runs[cell + cell + 1] = run_id
                        domains[cell] &= union
                    down_cells[c] = []
                    down_sums[c] = -1
                    down_run_ids[c] = -1
                sums = clue_get(token)
                if sums is None:
                    if token == b"\\":
                        sums = (-1, -1)
                    elif token[:1] == b"\\":
                        sums = (int(token[1:]), -1)
                    elif token[-1:] == b"\\":
                        sums = (-1, int(token[:-1]))
                    else:
                        sep = token.find(b"\\")
                        if sep >= 0:
                            sums = (int(token[sep + 1:]), int(token[:sep]))
                        else:
                            sums = (-1, -1)
                    if len(_CLUE_CACHE) > 4096:
                        _CLUE_CACHE.clear()
                    _CLUE_CACHE[token] = sums
                across_sum, down_sum = sums
                if across_sum >= 0:
                    across_run_id = next_run_id
                    next_run_id += 1
                    run_cells_append(None)
                    run_combos_append(None)
                if down_sum >= 0:
                    down_sums[c] = down_sum
                    down_run_ids[c] = next_run_id
                    next_run_id += 1
                    run_cells_append(None)
                    run_combos_append(None)
            c += 1
        if across_sum >= 0:
            cells = across_cells
            n = len(cells)
            total = across_sum
            combos = combos_table[n][total] if 2 <= n <= 9 and total < 46 else ()
            if not combos:
                raise ValueError("impossible run")
            run_id = across_run_id
            run_cells[run_id] = tuple(cells)
            run_combos[run_id] = combos
            buckets[len(combos)].append(run_id)
            union = union_table[n][total]
            for cell in cells:
                cell_runs[cell + cell] = run_id
                domains[cell] &= union
    for c in range(n_cols):
        if down_sums[c] >= 0:
            cells = down_cells[c]
            n = len(cells)
            total = down_sums[c]
            combos = combos_table[n][total] if 2 <= n <= 9 and total < 46 else ()
            if not combos:
                raise ValueError("impossible run")
            run_id = down_run_ids[c]
            run_cells[run_id] = tuple(cells)
            run_combos[run_id] = combos
            buckets[len(combos)].append(run_id)
            union = union_table[n][total]
            for cell in cells:
                cell_runs[cell + cell + 1] = run_id
                domains[cell] &= union
    queue = []
    for bucket in buckets:
        queue.extend(bucket)
    return domains, run_cells, run_combos, cell_runs, queue


def _propagate(domains, run_combos, run_cells, cell_runs, queue, initial=False):
    """Narrow domains in place; return False on contradiction."""
    if initial:
        pending = list(queue)
        in_queue = bytearray(b"\x01" * len(run_cells))
    else:
        in_queue = bytearray(len(run_cells))
        pending = []
        for run_id in queue:
            if run_id >= 0 and not in_queue[run_id]:
                in_queue[run_id] = 1
                pending.append(run_id)
    append = pending.append
    head = 0
    while True:
        try:
            run_id = pending[head]
        except IndexError:
            break
        head += 1
        in_queue[run_id] = 0
        cells = run_cells[run_id]
        combos = run_combos[run_id]

        assigned = 0
        assigned_count = 0
        open_cells = []
        oappend = open_cells.append
        open_union = 0
        for cell in cells:
            dom = domains[cell]
            if dom & (dom - 1):
                oappend(cell)
                open_union |= dom
            else:
                assigned |= dom
                assigned_count += 1
        if POPCOUNT[assigned] != assigned_count:
            return False
        if not open_cells:
            if assigned not in combos:
                return False
            continue

        if len(combos) == 1:
            if assigned & ~combos[0]:
                return False
            rem = combos[0] & ~assigned
            allowed = must = rem
        else:
            allowed = 0
            must = FULL
            feasible = None
            feasible_count = 0
            idx = 0
            for combo in combos:
                if assigned & ~combo:
                    if feasible is None:
                        feasible = list(combos[:idx])
                    idx += 1
                    continue
                rem = combo & ~assigned
                if rem & ~open_union:
                    if feasible is None:
                        feasible = list(combos[:idx])
                    idx += 1
                    continue
                for cell in open_cells:
                    if not domains[cell] & rem:
                        break
                else:
                    feasible_count += 1
                    allowed |= rem
                    must &= rem
                    if feasible is not None:
                        feasible.append(combo)
                    idx += 1
                    continue
                if feasible is None:
                    feasible = list(combos[:idx])
                idx += 1
            if not feasible_count:
                return False
            if feasible is not None:
                run_combos[run_id] = tuple(feasible)

        # Narrow by allowed; in the same pass track which must-digits
        # appear in exactly one open domain (once/twice), since those
        # placements are forced.  Must-digits are a subset of allowed,
        # so narrowing does not change the hit masks.
        once = 0
        twice = 0
        for cell in open_cells:
            old = domains[cell]
            if must:
                hit = old & must
                twice |= once & hit
                once |= hit
            new = old & allowed
            if not new:
                return False
            if new != old:
                domains[cell] = new
                base = cell + cell
                other = cell_runs[base]
                if other >= 0 and not in_queue[other] and (
                        other != run_id or not new & (new - 1)):
                    in_queue[other] = 1
                    append(other)
                other = cell_runs[base + 1]
                if other >= 0 and not in_queue[other] and (
                        other != run_id or not new & (new - 1)):
                    in_queue[other] = 1
                    append(other)
        if must:
            if once != must:
                return False
            unique = must & ~twice
            if unique:
                for cell in open_cells:
                    hit = domains[cell] & unique
                    if hit:
                        if hit & (hit - 1):
                            return False  # two must-digits, one blank
                        if domains[cell] != hit:
                            domains[cell] = hit
                            base = cell + cell
                            other = cell_runs[base]
                            if other >= 0 and not in_queue[other]:
                                in_queue[other] = 1
                                append(other)
                            other = cell_runs[base + 1]
                            if other >= 0 and not in_queue[other]:
                                in_queue[other] = 1
                                append(other)
    return True


def _search(domains, run_combos, run_cells, cell_runs):
    """MRV backtracking over propagated domains; returns domains or None."""
    best = -1
    best_size = 10
    for i, dom in enumerate(domains):
        size = POPCOUNT[dom]
        if 1 < size < best_size:
            best = i
            best_size = size
            if size == 2:
                break
    if best < 0:
        # Every run was checked when its last blank was assigned:
        # assignments always queue both of the blank's runs, and a
        # fully assigned run is validated against its combinations
        # when processed, so no leaf re-check is needed.
        return domains

    base = best + best
    queue = (cell_runs[base], cell_runs[base + 1])
    dom = domains[best]
    while dom:
        bit = dom & -dom
        dom ^= bit
        trial = domains[:]
        trial[best] = bit
        trial_combos = run_combos[:]
        if _propagate(trial, trial_combos, run_cells, cell_runs, queue):
            solved = _search(trial, trial_combos, run_cells, cell_runs)
            if solved is not None:
                return solved
    return None


def _solve_bytes(data):
    """Solve one puzzle (bytes); return solved bytes or None."""
    if not data:
        return b""
    try:
        domains, run_cells, run_combos, cell_runs, queue = _parse(data)
    except (ValueError, IndexError):
        return None
    if not _propagate(domains, run_combos, run_cells, cell_runs, queue,
                      initial=True):
        return None
    solved = _search(domains, run_combos, run_cells, cell_runs)
    if solved is None:
        return None
    out = bytearray(data)
    pos = -1
    find = data.find
    for dom in solved:
        pos = find(b".", pos + 1)
        out[pos] = _DIGIT_BYTES[dom.bit_length() - 1]
    return bytes(out)


def solve_puzzle(lines):
    """Solve one puzzle given as a list of text lines.

    Returns the solved lines, or None if the puzzle has no solution.
    """
    if not lines:
        return []
    solved = _solve_bytes("\n".join(lines).encode())
    if solved is None:
        return None
    return solved.decode().split("\n")


def solve_batch(text):
    """Solve every puzzle in a batch; return the output text."""
    if isinstance(text, bytes):
        data = text
        as_bytes = True
    else:
        data = text.encode()
        as_bytes = False
    if b"\r" in data:
        data = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    data = data.strip(b"\n")
    if not data:
        return b"\n" if as_bytes else "\n"
    blocks = [block for block in data.split(b"\n\n") if block.strip(b"\n")]
    solved_blocks = []
    cache = {}
    for block in blocks:
        block = block.strip(b"\n")
        solved = cache.get(block)
        if solved is None:
            solved = _solve_bytes(block)
            if solved is None:
                solved = block
            cache[block] = solved
        solved_blocks.append(solved)
    out = b"\n\n".join(solved_blocks) + b"\n"
    return out if as_bytes else out.decode()


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    names = []
    if os.path.isdir(in_dir):
        names = [n for n in sorted(os.listdir(in_dir)) if n.endswith(".in")]
    if names:
        os.makedirs(out_dir, exist_ok=True)
        for name in names:
            with open(os.path.join(in_dir, name), "rb") as fh:
                data = fh.read()
            out_name = name[:-3] + ".out"
            with open(os.path.join(out_dir, out_name), "wb") as fh:
                fh.write(solve_batch(data))
    else:
        sys.stdout.buffer.write(solve_batch(sys.stdin.buffer.read()))


if __name__ == "__main__":
    main()
