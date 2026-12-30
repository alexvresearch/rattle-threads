# When to compact in parallel

Start with `pool.filter_map(&items, f)`. It evaluates the callback on the pool and collects the matches on the caller. For a large batch, also time `pool.compact(pool.map(&items, f))`. The parallel collection step uses extra scheduling and temporary vectors to pack partitions and place their values into disjoint output slices. Both return the matches in input order.

In this run, at a four-thread budget and 262,144 rows, the two-step call took 41–48% less time for integer filters and 10–14% less for transformed records. It won all 36 paired filter comparisons at that size. At 256 rows it took 2.64–3.45 times as long. At one thread it lost all 24 integer-filter comparisons at 262,144 rows, even though collection used the serial loop. Measure on your target before choosing a path.

## Paired results

Each cell gives the median percentage change in elapsed time and the number of times the two-step call was faster in six rounds. Negative changes favor the two-step call. The identity map runs the same operation in both executables as a control.

### One thread

| Workload | Threshold | 2 rows | 256 rows | 8,192 rows | 262,144 rows |
| --- | ---: | ---: | ---: | ---: | ---: |
| Identity map | — | +0.0% (3/6) | +2.4% (1/6) | -1.2% (3/6) | -1.0% (5/6) |
| Integer | 0 | -6.3% (6/6) | +14.4% (1/6) | +11.1% (0/6) | +12.5% (0/6) |
| Integer | 1 | +1.7% (2/6) | +4.9% (1/6) | +10.8% (2/6) | +12.0% (0/6) |
| Integer | 15 | +1.4% (2/6) | +14.6% (1/6) | +9.3% (0/6) | +10.0% (0/6) |
| Integer | 16 | -0.4% (3/6) | +16.8% (2/6) | +16.1% (1/6) | +10.3% (0/6) |
| Record | 1 | +1.0% (2/6) | +1.0% (2/6) | -1.1% (3/6) | +1.3% (2/6) |
| Record | 15 | +3.3% (1/6) | -5.5% (4/6) | -4.0% (5/6) | -5.0% (6/6) |

### Four threads

| Workload | Threshold | 2 rows | 256 rows | 8,192 rows | 262,144 rows |
| --- | ---: | ---: | ---: | ---: | ---: |
| Identity map | — | +10.5% (0/6) | -1.2% (3/6) | +15.1% (0/6) | +3.4% (3/6) |
| Integer | 0 | +211.6% (0/6) | +164.4% (0/6) | +28.8% (1/6) | -41.7% (6/6) |
| Integer | 1 | +200.0% (0/6) | +229.7% (0/6) | +5.0% (2/6) | -41.4% (6/6) |
| Integer | 15 | +214.2% (0/6) | +245.0% (0/6) | +2.4% (3/6) | -41.3% (6/6) |
| Integer | 16 | +208.8% (0/6) | +238.7% (0/6) | -5.0% (5/6) | -47.8% (6/6) |
| Record | 1 | +168.7% (0/6) | +177.1% (0/6) | +2.4% (2/6) | -10.1% (6/6) |
| Record | 15 | +174.4% (0/6) | +167.5% (0/6) | -15.4% (6/6) | -14.0% (6/6) |

A threshold of `t` keeps an input ID when `id % 16 < t`. Thus 0 keeps none and 16 keeps all. At two rows both 15 and 16 keep both IDs. The integer filter returns each retained `u64`. The record workload uses 16 modular multiplications and returns four `u64` fields per match. The driver checks the fields against an independently calculated multiplier.

The 8,192-row results are mixed. For example, at four threads the dense record case won all six rounds but the unchanged identity control took 15% longer in the trial by median paired change. Even at 262,144 rows the four-thread control varied from 8% faster to 21% slower. Six pairs and a noisy control do not establish a universal crossover.

## Read the samples

Run these commands from the repository root. Reading the [672 observations](samples.csv) needs only Python 3.9 or later.

```sh
python3 benches/compact/bench.py
```

The reader checks the full six-round matrix, execution positions, retention counts, batch and repeat counts, positive median times and per-call conversions. It reports both median times in nanoseconds, the median and range of the six paired time changes, wins and ties. Each change is `trial / base - 1` for the same round and workload. The ratio of the two overall medians can differ.

## Reproduce locally

Use a clean checkout containing these files. The runner needs a POSIX shell, Python 3.9 or later, tar, Docker with Linux amd64 support and CPUs 0–3 available. The recorded run used the compiler image pinned in [toolchain.sh](../../toolchain.sh) and the Python image pinned in [run.sh](run.sh). Both images must be cached or downloadable.

```sh
unset RATTLE_SOURCE
sh benches/compact/run.sh > compact-local.csv
python3 benches/compact/bench.py compact-local.csv
```

The runner builds two optimized executables from the same library sources using `./run build-workload` in a temporary directory. [The generator](bench.py) changes only the two filter calls in [the base workload](base.rt) and checks the SHA-256 of each source. To inspect the generated code without Docker, run the following commands. The diff should show two changed call sites.

```sh
mkdir compact-sources
python3 benches/compact/bench.py --generate compact-sources
diff -u compact-sources/base.rt compact-sources/trial.rt
```

The recorded run used the compact implementation in this change on top of [the search cutoff revision](https://github.com/alexvresearch/rattle-threads/commit/bd2251d98b39586deea26ea69b9833bb96395f0e). The subsequent change to scoped job contracts was outside that timing run.

The recorded programs ran in a Linux amd64 container under translation on an Apple M4 Pro. These timings describe that environment only. Native amd64 performance was not measured. The container had four logical CPUs available for both budgets. Each pool budget includes the caller.

- Each round alternates which executable goes first and reverses the order of budget and size combinations. Each executable starts a fresh process per combination, warms the pool with two passes over the seven workloads, then measures 7, 7, 5 or 3 passes at the four increasing sizes.
- Each CSV row records the median batch time from those passes and the time per call. At 2 and 256 rows a batch contains 512 and 16 calls for one thread, or 4 and 2 calls for four threads. Larger cases time one call per batch. The first ID advances by a multiple of 16 using the previous first result when present. This keeps the selected positions stable.
- Timing includes mapping, collection, the rolling ID update and storing the result in a preallocated vector. Pool creation, input construction, warmups, validation, printing and destruction of returned vectors fall outside the timer. The workload checks every output and its order after timing. The CSV stores one median per measured batch series.
- These builds use `--unproved -O3`. Run `./run prove` separately to check the library proofs. The benchmark does not measure peak memory or guarantee scheduler progress.
