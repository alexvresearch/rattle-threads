"""Read the compact benchmark, generate its workloads or measure a new run."""
import argparse
import csv
import hashlib
import math
import os
from pathlib import Path
from statistics import median
import subprocess
import sys

HERE = Path(__file__).resolve().parent
HEADER = ("round position variant workers rows case retained_per_16 emitted "
          "batch_calls repeats median_batch_ns ns_per_call").split()
TESTS = (("map", 16), ("scalar", 0), ("scalar", 1), ("scalar", 15),
         ("scalar", 16), ("record", 1), ("record", 15))
REPEATS = {2: 7, 256: 7, 8192: 5, 262144: 3}
BATCH = {(1, 2): 512, (1, 256): 16, (4, 2): 4, (4, 256): 2}
WARMUPS = 2
ROUNDS = 6


def require(ok, message):
    if not ok:
        raise ValueError(message)


def schedule():
    sizes = [(workers, rows) for workers in (1, 4) for rows in REPEATS]
    for r in range(1, ROUNDS + 1):
        order = ("base", "trial") if r % 2 else ("trial", "base")
        for workers, rows in sizes if r % 2 else reversed(sizes):
            for position, variant in enumerate(order, 1):
                yield (r, position, variant, workers, rows)


def fields(job, case, rate):
    workers, rows = job[-2:]
    emitted = rows // 16 * rate + min(rows % 16, rate)
    return (*job, case, rate, emitted, BATCH.get((workers, rows), 1), REPEATS[rows])


def read(path):
    expected = {fields(job, case, rate) for job in schedule() for case, rate in TESTS}
    pairs = {}
    with path.open(newline="") as stream:
        rows = csv.reader(stream)
        require(next(rows, None) == HEADER, "unexpected CSV header")
        for index, row in enumerate(rows, 2):
            require(len(row) == len(HEADER), f"wrong column count at line {index}")
            key = tuple(x if i in (2, 5) else int(x) for i, x in enumerate(row[:-2]))
            require(key in expected, f"unexpected or duplicate sample at line {index}")
            expected.remove(key)
            r, _, variant, workers, n, case, rate, _, batch, _ = key
            elapsed, per_call = int(row[-2]), float(row[-1])
            require(elapsed > 0 and math.isfinite(per_call) and elapsed / batch == per_call,
                    f"invalid timing at line {index}")
            pairs.setdefault((workers, n, case, rate), {})[r, variant] = per_call
    require(not expected, f"missing {len(expected)} samples")
    print("threads rows case rate base_ns trial_ns change min max wins ties")
    for key, group in sorted(pairs.items()):
        base, trial = ([group[r, name] for r in range(1, ROUNDS + 1)]
                       for name in ("base", "trial"))
        ratios = [y / x for x, y in zip(base, trial)]
        print(*key, median(base), median(trial),
              *(f"{f(ratios)-1:+.1%}" for f in (median, min, max)),
              sum(y < x for x, y in zip(base, trial)), sum(y == x for x, y in zip(base, trial)))


def generate(dest):
    base = (HERE / "base.rt").read_text()
    trial = base.replace("pool.filter_map(input,", "pool.compact(pool.map(input,")
    trial = trial.replace("        })\n", "        }))\n").replace("        });\n", "        }));\n")
    for name, text, sha in (
        ("base", base, "28090c4400fed4e81a371497f64be54f0f824f3bbd18a9d9446314cfb63b11b3"),
        ("trial", trial, "8a6bd673af96120cb1422b443ce23c0679865b9f45bbed85af80258229525a34"),
    ):
        require(hashlib.sha256(text.encode()).hexdigest() == sha, f"{name} workload changed")
        (dest / (name + ".rt")).write_bytes(text.encode())


def measure():
    require(sorted(os.sched_getaffinity(0)) == [0, 1, 2, 3], "expected CPUs 0–3")
    for name in ("base", "trial"):
        print(name, hashlib.sha256(Path(name).read_bytes()).hexdigest(), file=sys.stderr)
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(HEADER)
    factor = pow(48271, 16, 2147483647)
    for job in schedule():
        _, _, name, workers, n = job
        repeats = REPEATS[n]
        batch = BATCH.get((workers, n), 1)
        args = [f"./{name}", str(workers), str(n), str(WARMUPS + repeats), str(factor), str(batch)]
        lines = subprocess.check_output(args, text=True, timeout=90).splitlines()
        require(len(lines) == (WARMUPS + repeats) * len(TESTS), f"bad sample count for {job}")
        for offset, (case, rate) in enumerate(TESTS):
            prefix = fields(job, case, rate)
            times = []
            for line in lines[offset::len(TESTS)]:
                label, threshold, count, roll, ns = line.split()
                require((label, int(threshold), int(count)) == prefix[5:8], f"bad result for {job}")
                require(int(roll) == (n + 15) // 16 * 16 * batch, f"bad rolling ID for {job}")
                times.append(int(ns))
            elapsed = median(times[WARMUPS:])
            require(elapsed > 0, f"timer resolution insufficient for {prefix}")
            writer.writerow((*prefix, elapsed, elapsed / batch))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--generate", type=Path, metavar="DIRECTORY")
    mode.add_argument("--measure", action="store_true")
    parser.add_argument("csv", nargs="?", type=Path, default=HERE / "samples.csv")
    args = parser.parse_args()
    if args.generate:
        generate(args.generate)
    elif args.measure:
        measure()
    else:
        read(args.csv)
