# Fastest Run-Length Decoder in Python 3.13

[![make.fun](https://make.fun/badge/u-anhtan7d123-fastest-run-length-decoder-in-python-3-046114c8.svg)](https://make.fun/bounty/u-anhtan7d123-fastest-run-length-decoder-in-python-3-046114c8?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-fastest-run-length-decoder-in-python-3-046114c8)
[![rank](https://make.fun/badge/u-anhtan7d123-fastest-run-length-decoder-in-python-3-046114c8/rinu2347-max/run-length-decoder-20261224/rank.svg)](https://make.fun/bounty/u-anhtan7d123-fastest-run-length-decoder-in-python-3-046114c8/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-fastest-run-length-decoder-in-python-3-046114c8)
[![reward](https://make.fun/badge/u-anhtan7d123-fastest-run-length-decoder-in-python-3-046114c8/rinu2347-max/run-length-decoder-20261224/reward.svg)](https://make.fun/bounty/u-anhtan7d123-fastest-run-length-decoder-in-python-3-046114c8?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-fastest-run-length-decoder-in-python-3-046114c8)


Entry for the make.fun bounty
[u-anhtan7d123-fastest-run-length-decoder-in-python-3-046114c8](https://make.fun/bounty/u-anhtan7d123-fastest-run-length-decoder-in-python-3-046114c8):
a Python 3.13, standard-library-only program, run as `python3 main.py`,
that reads one line of run-length encoded pairs from standard input and
writes the decoded string to standard output. Among entries passing all
hidden tests, the lowest total CPU time over repeated timed runs (net of
a null-entry control) wins — so this entry optimises start-up cost as
well as decode throughput.

## Interface

```console
$ echo a3b2c1 | python3 main.py
aaabbc
```

- Input: one line of pairs — a lowercase ASCII letter `a`–`z` followed by
  a positive decimal count (any number of digits), e.g. `a3b2c1`,
  `a10b25c100`. A trailing newline / CRLF is fine; input without a
  trailing newline also works.
- Output: exactly the decoded string on stdout (no extra trailing
  newline).
- Harmless extensions beyond the brief: surrounding/internal whitespace
  is ignored, counts may have leading zeros (`a03` → `aaa`), and a `0`
  count contributes nothing. Empty input produces empty output.

## Algorithm

Two paths, chosen by input size and shape (`main.py` is heavily
commented; summary here):

1. **General path (default).** One pass over the input `bytes`.
   Iterating `bytes` yields ints, so classification is two integer
   compares (`byte > 96` = letter, `byte > 47` = digit, anything else is
   whitespace and ignored — no input strip/copy needed). The current
   letter is kept as a pre-built one-byte `bytes` from a tuple literal
   (zero build cost, no `bytes([c])` allocation per run), each finished
   run is appended as `letter * count` (C-level repeat), and a single
   `b"".join` assembles the output. A `b""` sentinel removes the
   first-run branch.
2. **Single-digit fast path (input ≥ 1024 bytes, all counts 0–9).**
   Strict letter/digit alternation is detected with two C-level
   `bytes.translate(None, delete=...)` membership checks on the even/odd
   slices. Then slices + `translate` convert letters to indices 0–25 and
   digits to values 0–9, and nested `map` objects —
   `map(operator.mul, map(singles.__getitem__, letters), digits)` —
   expand every run with **no Python bytecode executed per pair**;
   `b"".join` finishes. `operator` is already loaded at interpreter
   start-up and is imported lazily inside this branch only.

I/O is binary (`sys.stdin.buffer.readline` / `sys.stdout.buffer.write`):
no text decoding, one read, one write. The only imports are `sys`
(always loaded) and, on the fast path, `operator` (already loaded).

### Why not regex / replace tricks?

Measured in-process on this machine (100k random single-digit pairs,
200 KB in, ~500 KB out; min of repeats):

| approach | time |
|---|---:|
| `re.findall` pairs + list comprehension | ~65 ms |
| 9 × `re.sub` (one per digit) | ~172 ms |
| 234 × `bytes.replace` (letter × digit) | ~275 ms |
| hand-rolled byte loop (general path) | ~40 ms |
| `map`/`translate` fast path | ~17 ms |

Regex also costs ~5 ms of import time per process, which dominates
small inputs when ranking is net of a null-entry control — so `re` is
never imported. A general `translate`+`split`+`map(int, …)` variant for
multi-digit counts was benchmarked too and was only break-even versus
the byte loop (slower for uniform counts like `a10b10…`), so multi-digit
inputs stay on the simpler, robust byte loop.

## Complexity

Let *n* = input bytes, *k* = number of pairs, *m* = output bytes.

- Time: **O(n + m)** on both paths. The general path executes a small
  constant amount of Python per input byte; the fast path executes O(1)
  Python total and does its O(n + m) work in C (`translate`, `map`,
  `join`). Run expansion and output assembly are single C-level
  repeats/copies, so huge counts (e.g. `a50000000`) cost one allocation
  and one copy, not per-character work.
- Memory: **O(m + k)** — the list of run parts plus the joined output
  (the fast path additionally holds O(n) slice/translate buffers).
  Nothing is proportional to the count *value* beyond the output itself.

## Benchmark

`python3 benchmark.py` (add `--quick` for fewer runs) times `main.py`
end-to-end as a subprocess — start-up included, as judged — and
verifies every output by SHA-256 against an independent reference
decoder. Local results (Python 3.12.3 on a shared, CPU-throttled VM;
the bounty targets Python 3.13, and absolute numbers here are dominated
by ~27 ms of interpreter start-up on this box — relative behaviour is
what transfers):

```
python 3.12.3  runs/workload=5
workload                                  in        out    min ms  median ms  out MB/s
small (a3b2c1)                             7          6     26.99      29.15       0.0
1k pairs, 1-digit counts                2001       4995     26.85      27.75       0.2
100k pairs, 1-digit counts            200001     499647     49.37      86.53      10.1
20k pairs, counts <= 999               77758    9944416     91.97     114.38     108.1
few huge counts (10 MB out)               17   10000000     62.23     100.92     160.7
one huge count (50 MB out)                10   50000000    300.30     577.57     166.5
```

## Tests

```console
$ python3 -m unittest -v
```

28 tests, all through the real stdin/stdout interface: the brief's
example, exact-output (no trailing newline), CRLF / missing newline,
empty input, every letter, count boundaries (1, 9, 10, 99, 100, 999,
1000, 12345), leading zeros, zero counts, same-letter adjacent runs,
million-scale counts, fast-path inputs above the 1024-byte threshold
(including all-ones, all-nines, same-letter, and threshold-boundary
sizes), multi-digit fallback, 300 randomised inputs checked against an
independent regex oracle, plus stdlib-only-import and < 1 MiB
repository-size checks.

## Files

- `main.py` — the entry (run as `python3 main.py`).
- `test_main.py` — unittest suite.
- `benchmark.py` — end-to-end benchmark with output verification.
- `LICENSE` — MIT.
