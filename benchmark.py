"""Benchmark main.py end-to-end (process start-up included, as judged).

Usage:
    python3 benchmark.py            # default repetitions
    python3 benchmark.py --quick    # fewer repetitions
    python3 benchmark.py --runs 50  # explicit repetitions per workload

Each workload's output is verified (length + SHA-256) against an
independent reference decoder before timing.
"""

import argparse
import hashlib
import random
import re
import statistics
import string
import subprocess
import sys
import time
from pathlib import Path

MAIN = Path(__file__).with_name("main.py")


def reference(data: bytes) -> bytes:
    return b"".join(
        letter * int(count)
        for letter, count in re.findall(rb"([a-z])(\d+)", data)
    )


def workloads() -> list[tuple[str, bytes]]:
    rng = random.Random(20261224)
    single = "".join(
        rng.choice(string.ascii_lowercase) + str(rng.randint(1, 9))
        for _ in range(100_000)
    ).encode()
    multi = "".join(
        rng.choice(string.ascii_lowercase) + str(rng.randint(1, 999))
        for _ in range(20_000)
    ).encode()
    return [
        ("small (a3b2c1)", b"a3b2c1\n"),
        ("1k pairs, 1-digit counts", single[:2_000] + b"\n"),
        ("100k pairs, 1-digit counts", single + b"\n"),
        ("20k pairs, counts <= 999", multi + b"\n"),
        ("few huge counts (10 MB out)", b"a5000000b5000000\n"),
        ("one huge count (50 MB out)", b"z50000000\n"),
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=15)
    parser.add_argument("--quick", action="store_true",
                        help="use 5 runs per workload")
    args = parser.parse_args()
    runs = 5 if args.quick else args.runs

    print(f"python {sys.version.split()[0]}  runs/workload={runs}")
    print(f"{'workload':34s} {'in':>9s} {'out':>10s} "
          f"{'min ms':>9s} {'median ms':>10s} {'out MB/s':>9s}")
    for name, data in workloads():
        expected = reference(data)
        expected_hash = hashlib.sha256(expected).hexdigest()
        times = []
        for _ in range(runs):
            start = time.perf_counter()
            proc = subprocess.run(
                [sys.executable, str(MAIN)],
                input=data,
                capture_output=True,
                timeout=120,
            )
            times.append(time.perf_counter() - start)
            assert proc.returncode == 0, proc.stderr
            assert hashlib.sha256(proc.stdout).hexdigest() == expected_hash, name
        best = min(times)
        print(f"{name:34s} {len(data):9d} {len(expected):10d} "
              f"{best * 1000:9.2f} {statistics.median(times) * 1000:10.2f} "
              f"{len(expected) / best / 1e6:9.1f}")


if __name__ == "__main__":
    main()
