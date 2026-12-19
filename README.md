# Kakuro Blitz — exact solver

![Kakuro Blitz](docs/intro.png)

A fast exact Kakuro solver in one Python file (standard library only),
built following the make.fun bounty
[Kakuro Blitz: Fastest Python Solver](https://make.fun/bounty/u-namduong-dev1809-kakuro-blitz-fastest-python-solver-16d40886)
for reuse. It was not submitted to the competition.

## Format

Input is a batch of puzzles separated by one empty line. A puzzle is
R rows of C cells separated by one space. A cell is `.` (a blank to
fill with a digit 1–9) or a clue `D\A`, where `D` is the sum of the
run of blanks directly below and `A` the sum of the run directly to
the right; either side may be empty (`16\`, `\23`, or `\` alone for a
cell with no clue). Every run has 2–9 blanks; digits in a run sum to
its clue and never repeat.

Output is the same grids in the same order and layout, with every `.`
replaced by its digit and one empty line between grids.

## Running

Grading mode: reads the batch from the only `.in` file in `/input`
(or `$MAKEFUN_INPUT_DIR`) and writes the matching `.out` file in
`/output` (or `$MAKEFUN_OUTPUT_DIR`).

```sh
python3 main.py            # file mode when /input holds a batch
python3 main.py < batch.in # stdin/stdout fallback for local use
```

Example input:

```
\ \ \ \ \
\ 17\ 6\ 8\ 12\
\16 . . . .
\27 . . . .
\ \ \ \ \
```

## Algorithm

- Precomputed digit-combination tables for every run length (2–9)
  and sum: each combination is a bitmask over digits 1–9.
- Each blank's domain is a bitmask, initially the intersection of
  its two runs' combination unions.
- Constraint propagation with a FIFO work queue over runs, seeded
  with the fewest-combination runs first: a run keeps only the
  combinations still compatible with its blanks' domains (assigned
  digits included, every open blank able to take a remaining digit,
  every remaining digit placeable); blanks narrow to the digits
  surviving combinations allow; a must-digit (present in every
  surviving combination) that only one blank can take is placed
  immediately (tracked with once/twice digit masks in the same pass).
- Each run's surviving combinations are cached in the search state
  and only shrink along a branch, so re-examining a run is cheap.
- Parsing is a single segment-tracking pass over the input bytes
  (clue tokens cached, run ids in clue order); solved grids are
  produced by patching the input bytes, and exact duplicate puzzles
  in a batch are solved once.
- When propagation stalls, MRV backtracking (fewest candidate digits
  first) with propagation at every node. The solver is exact: it
  returns a solution iff one exists.

## Verification

- make.fun dev examples (grade-local, process driver): score 100,
  3/3 cases, including the 179-puzzle practice batch, byte-identical
  to the reference outputs; L1 regrade reproduced byte for byte.
- Differential tests against an independent brute-force solver on
  randomly generated puzzles (plus clue-sum mutations): every output
  independently validated (run sums, no repeated digit), exact match
  whenever the brute force proves the solution unique, and agreement
  on unsatisfiable instances. See the notes directory beside this
  project in the workspace where it was built.
- Local timing (Python 3.13, shared VM, interleaved best-of): the
  179-puzzle practice batch solves in about 86 ms of CPU time
  (about 111 ms wall including interpreter start), down from about
  101 ms CPU before the optimization pass (FIFO queue seeded by
  combination count, single-combination fast path, once/twice
  must-digit tracking, bytes parsing/output, duplicate caching).
  A clue-mutated all-unsatisfiable variant of the batch improved
  from about 116 ms to about 97 ms CPU.

## License

MIT — see [LICENSE](LICENSE).
