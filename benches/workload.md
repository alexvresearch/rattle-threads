# Vibration monitoring on four channels

[Updated measurements and replay instructions](workload-optimization.md) cover the current code.
The measurements below describe the [earlier implementation](https://github.com/alexvresearch/rattle-threads/tree/f7ba2e8fb0832342996721b7f920e5c91eca30d8).

A monitoring service needs a compact report from four accelerometer recordings.
Each channel contains 4,194,304 signed 16-bit samples. The deterministic signal
combines a triangle wave, seeded noise and short impacts. It models periodic
machinery with occasional jolts. The signal is synthetic and stays in memory.

For each non-overlapping window of 4,096 samples, report the signed sum, sum
of squares, peak absolute amplitude and number of sign changes. These support
bias, RMS, peak and crossing-rate checks. Zero counts as nonnegative and each
window starts a fresh crossing count. Both programs accumulate amplitudes and
energy in signed 64-bit integers. Compare every field exactly in channel and
window order, for 4,096 rows and 16,384 integers in all.

## What the clock covers

Each program prepares the same 32 MiB of samples, then processes the whole batch
once to warm the workers. The timed batch starts before dispatch. Three jobs
borrow one recording each and the caller processes the fourth. The clock stops
when all four result vectors have been collected in order. Times are elapsed
nanoseconds per batch. Input generation, worker startup during warm-up, comparing
the two batches, printing, cross-checking and process shutdown are outside the
timer.

[Rattle](workload.rt) uses `Pool::new(4)` and `Pool::scope` with three spawned
jobs. [Rust](workload.rs) uses `std::thread::scope` with three workers that
stay alive across both batches. Each has capacity-one channels for input and
output. This gives both sides worker reuse without a third-party scheduler.
The Rattle pool can run queued work on the caller. Rust assigns each job to
one fixed worker. Four participants is a budget, with no CPU affinity guarantee.

This measures a balanced, memory-intensive scan including dispatch and collection.
It cannot isolate scheduler overhead or predict behavior with uneven jobs,
cold thread creation or live device I/O.

## Local measurements

| Implementation | Median (ms) | Min–max (ms) |
| --- | ---: | ---: |
| Rattle | 9.409 | 9.173–9.638 |
| Rust 1.100.1 scoped threads | 2.878 | 2.849–2.936 |

All 16,384 integers agreed across 4,096 windows. The two implementations differ in job dispatch and compiled loop code.

[All seven pairs and source hashes](workload.json) · [Rattle program](workload.rt) · [Reference and checks](workload.py) · [Timing driver](measure.py)

## Does the gap come from dispatch?

A separate [seven-round control](workload-controls.json) kept the input
generator, window calculation, output order and validation. The serial
programs used identical source. Each called `analyze` on all four channels
in order and collected the four vectors, with no pool or channel messages.
The four-participant programs used the original binaries. Each round ran
all four programs, reversing their order in alternate rounds.

| Execution | Rattle median (range), ms | Rust median (range), ms |
| --- | ---: | ---: |
| Serial | 34.295 (33.893–34.592) | 10.453 (10.091–10.549) |
| Four participants | 9.398 (9.141–9.529) | 2.866 (2.810–3.083) |

Four participants reduced elapsed time by a factor of about 3.65 in both
implementations. The serial gap was already present. Profile the compiled
scan before changing the scheduler. These runs cannot identify the particular
compiler or CPU behavior responsible.

Measured on 27 December 2026 using [library revision cd58f0a](https://github.com/alexvresearch/rattle-threads/tree/cd58f0ae7fe71604cfecb5c83eb5a28c04afd271).
An Apple M4 Pro ran Linux x86-64 containers under translation in an eight-vCPU
ARM Linux VM. These timings describe this workload and environment. Native
hardware, other inputs and different compiler settings can change the result.

The driver checks a preliminary pair and rejects missing, extra and malformed
output. It then runs seven pairs in fresh processes with one warm-up per side,
alternating which side goes first. Every pair must pass the output checks.
The library proof build ran separately. The timed program uses `-O3` and
`--unproved`. The timing harness and comparison are runtime checks.

## Reproduce the comparison

Use a Linux x86-64 environment with Python 3.12 and the repository’s usual build prerequisites. The Rust build used Rust 1.100.1. From the repository root run

```sh
set -e
mkdir -p .work/bench
./run build-workload > .work/bench/workload
chmod +x .work/bench/workload
rustc --edition=2024 -O benches/workload.rs -o .work/bench/peer
python3.12 -B benches/measure.py .work/bench/workload
```

Append `--smoke` to the last command for a single correctness check.
