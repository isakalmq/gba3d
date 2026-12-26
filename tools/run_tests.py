#!/usr/bin/env python3
"""Runs a doctest binary's test cases in several processes at once (`make test`,
`make client-test`, `make test-sanitize`).

    tools/run_tests.py BINARY [DOCTEST OPTIONS]      # JOBS=N: processes at once (default: every core)

The cases are cut into short runs of neighbours (doctest's --first and --last), which the
processes take in turn. Every case still runs exactly once: the cases the runs report (with
--duration) must add up to doctest's count, or this fails. A failing run's output is printed whole; the others' only
when doctest options are given (say --duration=true, or -tc="*ledge*").
"""

import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

RUNS_PER_JOB = 12  # more, shorter runs even out the slow cases; each costs a process start


def main() -> int:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    binary, options = sys.argv[1], sys.argv[2:]
    jobs = int(os.environ.get("JOBS") or os.cpu_count() or 1)

    counted = subprocess.run([binary, *options, "--count", "--no-colors"], capture_output=True, text=True)
    m = re.search(r"unskipped test cases passing the current filters: (\d+)", counted.stdout)
    total = int(m.group(1)) if m else 0
    if jobs == 1 or total < 2:  # nothing to share out, or an option such as --help or -ltc
        return subprocess.run([binary, *options]).returncode

    size = max(1, -(-total // (jobs * RUNS_PER_JOB)))

    def run(first: int) -> tuple[int, str]:
        last = min(first + size - 1, total)
        r = subprocess.run(
            [binary, *options, f"--first={first}", f"--last={last}", "--duration=true", "--no-colors"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
        )
        return r.returncode, r.stdout

    ran = failed = 0
    with ThreadPoolExecutor(jobs) as pool:
        for done in as_completed([pool.submit(run, first) for first in range(1, total + 1, size)]):
            code, output = done.result()
            ran += len(re.findall(r"^\d+\.\d+ s: ", output, re.M))
            failed += code != 0
            if code != 0 or options:
                print(output, flush=True)
    if failed:
        print(f"run_tests: FAILED, in {failed} of the runs above ({total} test cases)")
        return 1
    if ran != total:
        print(f"run_tests: FAILED, {ran} test cases ran of {total}")
        return 1
    print(f"run_tests: all {total} test cases passed ({jobs} at a time)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
