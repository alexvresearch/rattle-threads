<p align="center"><img src="assets/join.svg" width="96" alt=""></p>
<h1 align="center">Threads for Rattle</h1>
<p align="center">A thread pool with scoped jobs and parallel loops.</p>
<p align="center">
  <a href="https://github.com/alexvresearch/rattle-threads/releases/latest"><img src="https://img.shields.io/github/v/release/alexvresearch/rattle-threads" alt="Latest release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/alexvresearch/rattle-threads" alt="Apache License 2.0"></a>
</p>
<p align="center">
  <strong><a href="#quick-start">Quick start</a></strong> ·
  <a href="docs/README.md">Guide</a> ·
  <a href="API.md">API reference</a> ·
  <a href="#benchmarks">Benchmarks</a> ·
  <a href="#contributing">Get help</a>
</p>

**rattle-threads** runs your code on several threads that wait between calls, in
[Rattle](https://github.com/anthropics/rattle).

- **Loops** over slices, vectors and ranges, with results in order
- **Scopes** that start jobs of any kind, which can borrow local data
- **Reductions** and chunks, also in place
- **Errors** as values: the first one in order, whichever thread finished first
- **Nested calls** from any thread, all on the same workers

The [proofs](CONTRIBUTING.md#proof-coverage) show that each returned result belongs
to the right input, in order. If the system refuses a shared worker, the caller does
the work itself. The crate declares `#![total]`, but operations that run
callbacks, including `map`, `join`, `scope` and reductions, are `#[partial]`.
Their termination is unproved even if every callback returns.

Shared helper threads serve the whole process. Dropping a `Pool` does
not stop them. They remain available until the process exits.

In 0.2.0, [dedicated worker groups](API.md#dedicated-worker-groups)
offer separate threads with group labels and explicit shutdown.
A refused start closes the group and drains earlier workers.

**Using 0.2.0?** Pass a positive width to `each_chunk` and
`threads_loops::partition`. Without proofs, zero can cause an endless loop
on a nonempty slice. The current source treats zero as one.

## Quick start

You need Docker with Linux x86-64 and AVX2. On Apple silicon it runs under
translation. You can also [use a compiler that you built](docs/install.md#use-a-compiler-that-you-built).

```sh
git clone --branch v0.2.0 https://github.com/alexvresearch/rattle-threads.git
cd rattle-threads
./run examples/loops.rt
```

The [example](examples/loops.rt) prices an order.

```rust
use threads::Pool;

/// Prices an order, line by line.
fn main() {
    let pool = Pool::available();
    let cents = [250u64, 1999, 40, 725];
    let counts = [4u64, 1, 25, 2];

    let lines = pool.map_range(0..cents.len(), |i| cents[i] * counts[i]);
    let total = pool.map_reduce(&lines, |line| *line, |a, b| a + b);
    println!("lines {lines:?}");
    println!("total {total:?}");

    let mut rounded = lines;
    pool.each_mut(&mut rounded, |line| *line = *line / 100 * 100);
    println!("rounded {rounded:?}");
}
```

```text
lines [1000, 1999, 1000, 1450]
total Some(5449)
rounded [1000, 1900, 1000, 1400]
```

[Add the library to a project](docs/install.md#import-the-bazel-library)

## Examples

| Program | What it shows |
| --- | --- |
| [join_handles.rt](examples/join_handles.rt) | Collecting daily totals in order after a scope closes |
| [jobs.rt](examples/jobs.rt) | Starting jobs without keeping handles, and knowing when all are done |
| [apart](examples/apart/src/main.rt) | Two groups of threads with one label, stopped one at a time |
| [scope.rt](examples/scope.rt) | Three jobs of different kinds that read one text |
| [quickstart.rt](examples/quickstart.rt) | Two sums at once, each of which can fail |
| [try_map.rt](examples/try_map.rt), [try_map_in_place.rt](examples/try_map_in_place.rt) | The first account that can't pay, and an update that happens in full or not at all |
| [try_join_all.rt](examples/try_join_all.rt) | A list of jobs that each own their data |
| [fold_chunks.rt](examples/fold_chunks.rt), [map_chunks_mut.rt](examples/map_chunks_mut.rt) | The longest outage in a log, and clipped pixels |
| [generate.rt](examples/generate.rt) | Making a vector of overlapping sample windows |
| [fill_by_index.rt](examples/fill_by_index.rt) | Pricing two orders in the same output buffer |
| [zip_map.rt](examples/zip_map.rt) | Pricing weighted print batches at different rates |
| [weighted_chunks.rt](examples/weighted_chunks.rt) | Fair shares for rows of uneven cost |
| [nested_products.rt](examples/nested_products.rt) | A parallel loop inside two parallel jobs |

Run one with `./run examples/scope.rt`.

The [sensor example](examples/sensors/README.md) uses four local libraries to
decode readings, compare sparse and dense scores, and list alerts in sample
order. It has its own runner.

## Benchmarks

Four threads, against starting four new ones for each call. Lower is better.

| Work | One thread | Pool of 4 | 4 new threads |
| --- | ---: | ---: | ---: |
| Map 1,000,000 items, almost no work | 451 µs | 352 µs | 302 µs |
| Map 1,000,000 items, 20 steps each | 5,928 µs | 2,075 µs | 1,969 µs |
| Map 10,000 items, 200 steps each | 1,342 µs | 397 µs | 541 µs |
| Map 4 items, 1,000,000 steps each | 3,548 µs | 1,033 µs | 1,146 µs |
| 1,000 times `join` of two tiny closures | | 0.24 ms | 55 ms |

The pool helps most with small calls. For a million cheap items, new threads are still a
little faster. These are the best of 15 runs in Linux x86-64 Docker under Rosetta on an
Apple M4 Pro. [All numbers and how to run them](benches/README.md)

## Documentation

[Guide](docs/README.md) · [API reference](API.md) · [Changelog](CHANGELOG.md) · [Roadmap](ROADMAP.md)

## Contributing

[Report a bug](https://github.com/alexvresearch/rattle-threads/issues) or read the
[contribution guide](CONTRIBUTING.md) for local tests and proof checks.

## License

Copyright 2026 [alexvresearch](https://github.com/alexvresearch). Licensed under the
[Apache License 2.0](LICENSE).

The worker and chunk crates began in [Rattle Tensor](https://github.com/alexvresearch/rattle-tensor)
and the owned join in [Rattle Parallel](https://github.com/alexvresearch/rattle-parallel). The chunk
contract includes material adapted from `examples/chunks` in
[Rattle](https://github.com/anthropics/rattle), copyright 2026 Anthropic PBC.
