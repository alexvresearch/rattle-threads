# Scanning four vibration channels

Changing the sample loop cut median batch time by **78.7%** in this run.
The [workload](workload.md) and reference use the same inputs, timing boundaries
and accuracy checks as the [previous comparison](https://github.com/alexvresearch/rattle-threads/tree/f7ba2e8fb0832342996721b7f920e5c91eca30d8/benches/workload.md).

| Implementation | Median (ms) | Range (ms) |
| --- | ---: | ---: |
| Rattle before | 9.340 | 9.222–9.652 |
| Rattle after | 1.989 | 1.968–2.382 |
| Rust scoped threads | 2.864 | 2.843–2.992 |
| Rust with the same scan change | 2.761 | 2.728–2.942 |

[Seven rounds and binary hashes](workload-optimization.json) · [Timing driver](revisions.py)

## What changed

Only the caller's [window calculation](workload.rt) changed. Each signed
16-bit square fits in 32 bits. The totals still use 64 bits. Peak magnitude
and the number of sign changes fit in unsigned 16-bit integers. Comparing
sign bits handles zero as nonnegative. Each 4,096-sample window starts fresh.

The [previous serial comparison](workload.md#does-the-gap-come-from-dispatch)
also showed a gap without dispatch. We kept the pool and the three Rust
workers unchanged. The fourth row applies exactly the new calculation to
[Rust](workload.rs) as well. All four binaries agreed on 16,384 integers
per batch. The difference in elapsed time tells us about the compiled
scan in this workload. It does not establish a faster scheduler.

The [scan test](test-analysis.sh) compares the caller with a direct calculation
on every signed 16-bit value, a full window of minimum values, short tails
and boundary crossings. The four library proof targets passed. The caller
and timing programs have runtime checks only.

## How to repeat the run

Measured on 27 December 2026 on an Apple M4 Pro with eight virtual CPUs
in an ARM Linux VM running translated Linux x86-64 containers. Native
results may differ. The harness checks one preliminary round, then runs
seven rounds in fresh processes with a warm-up per program. It rotates
the order and reverses direction after each cycle. Each round must pass
the original peer checks and produce identical output across revisions,
excluding the timer. Only the application work inside each timer counts.
The Rattle programs use `-O3 --unproved`. Proof checks run separately.

From a checkout of this revision with the [usual prerequisites](workload.md#reproduce-the-comparison),
build [the previous version](https://github.com/alexvresearch/rattle-threads/tree/f7ba2e8fb0832342996721b7f920e5c91eca30d8) in a temporary folder. The first
binary must match the previous benchmark's SHA-256 to reproduce this exact
build. Different compilers or build environments can change that hash.

```sh
set -e
mkdir -p .work/bench
before=$(mktemp -d)
git archive f7ba2e8fb0832342996721b7f920e5c91eca30d8 | tar -xf - -C "$before"
(cd "$before" && ./run build-workload) > .work/bench/before
./run build-workload > .work/bench/after
chmod +x .work/bench/before .work/bench/after
rustc --edition=2024 -O benches/workload.rs -o .work/bench/peer
python3.12 - <<'PYTHON'
from pathlib import Path

def analyze(source):
    start = source.index('fn analyze(')
    return source[start:source.index('\n}', start) + 2]

rust = Path('benches/workload.rs').read_text()
rattle = Path('benches/workload.rt').read_text()
Path('.work/bench/control.rs').write_text(rust.replace(analyze(rust), analyze(rattle)))
PYTHON
rustc --edition=2024 -O -o .work/bench/control - < .work/bench/control.rs
sh benches/test-analysis.sh
python3.12 -B benches/revisions.py .work/bench/before .work/bench/after .work/bench/control
```
