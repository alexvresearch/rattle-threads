# Benchmarks

[When to try parallel compaction instead of `filter_map`](compact/README.md)

[Before and after the latest change to the vibration scan](workload-optimization.md)

See [four-channel vibration monitoring](workload.md) for a full batch comparison with Rust scoped threads.

Lower is better. "New threads" uses `std::thread::scope` with one even part per thread.

| Map | One thread | Pool of 4 | 4 new threads |
| --- | ---: | ---: | ---: |
| 1,000,000 items, almost no work | 451 µs | 352 µs | 302 µs |
| 1,000,000 items, 20 steps each | 5,928 µs | 2,075 µs | 1,969 µs |
| 10,000 items, almost no work | 4.7 µs | 6.2 µs | 81 µs |
| 10,000 items, 200 steps each | 1,342 µs | 397 µs | 541 µs |
| 100 items, 20,000 steps each | 1,770 µs | 559 µs | 645 µs |
| 4 items, 1,000,000 steps each | 3,548 µs | 1,033 µs | 1,146 µs |

A step is one multiplication and one addition.

| 1,000 small calls | Pool of 4 | New threads |
| --- | ---: | ---: |
| `join` of two tiny closures | 0.24 ms | 55 ms |
| Tiny jobs in one scope | 0.51 ms | 41 to 65 ms |

## What to take from it

- A call costs well under a microsecond, against about 55 for new threads. So small loops are where the pool helps most.
- For a million cheap items, new threads were 5 to 17 percent faster in these measurements. Since 0.2.0, `Pool::map`, `map_owned` and `map_range` write parallel results directly into disjoint slots of the output vector. Rerun the benchmark for current timings.
- 10,000 items with almost no work are faster on one thread.

## Against Rattle Parallel

The same map with four threads in [Rattle Parallel](https://github.com/alexvresearch/rattle-parallel) 0.3.1.

| Map | Threads | Parallel |
| --- | ---: | ---: |
| 1,000,000 items, almost no work | 501 µs | 329 µs |
| 1,000,000 items, 20 steps each | 2,122 µs | 1,904 µs |
| 10,000 items, almost no work | 6.6 µs | 20 µs |
| 10,000 items, 200 steps each | 395 µs | 414 µs |
| 100 items, 20,000 steps each | 556 µs | 1,770 µs |
| 4 items, 1,000,000 steps each | 1,021 µs | 3,548 µs |

Parallel keeps a few heavy items on one thread, and is faster for many cheap ones. This table is
from another run than the ones above.

Each time is the best of 15 runs in Linux x86-64 Docker under Rosetta on an Apple M4 Pro. Another
machine will give other numbers.

## Reproduce

```sh
./run benches/speed.rt
```

This runs the first two tables.
