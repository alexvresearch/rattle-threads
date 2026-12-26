<p align="center"><img src="assets/join.svg" width="90" alt=""></p>
<h1 align="center">Threads for Rattle</h1>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#use-from-another-project">Install</a> ·
  <a href="#compare-two-transformations">Tensor</a> ·
  <a href="#operations">API</a> ·
  <a href="#what-the-checks-cover">Verification</a> ·
  <a href="LICENSE">License</a>
</p>

Run two independent calculations, transform a slice in order, or update disjoint chunks in place. A caller shares work with reusable helper threads on x86-64 Linux. Each operation waits for its callbacks to finish, so they can borrow local data.

## Quick start

Total two sets of payments independently. Both callbacks report overflow as a value. If they both fail, the caller sees the error from the sales calculation.

```rust
use threads::Pool;

fn total(values: &[usize]) -> Result<usize, &'static str> {
    let mut sum = 0usize;
    for value in values {
        let Some(next) = sum.checked_add(*value) else { return Err("overflow"); };
        sum = next;
    }
    Ok(sum)
}

fn main() {
    let pool = Pool::new(2);
    let sales = [12usize, 18, 30];
    let refunds = [4usize, 5];
    match pool.try_join(|| total(&sales), || total(&refunds)) {
        Ok((sold, returned)) => println!("sales {sold}, refunds {returned}"),
        Err(error) => println!("{error}"),
    }
}
```

From the library checkout, run [this example](examples/quickstart.rt) with Docker and the pinned Rattle image. The runner uses the local image offline.

```sh
docker pull --platform linux/amd64 ghcr.io/rattle-tools/rattle@sha256:63a26ab8cb51849f2247d9e47f4b2af3a6fcb786e558e908f761bcdba9cdddc8
./run example
```

```text
sales 60, refunds 9
```

## Use from another project

This development version uses a local checkout. With both projects side by side, add these entries to the consumer’s `MODULE.bazel` alongside its existing Rattle dependency.

```starlark
bazel_dep(name = "rattle_threads")
local_path_override(module_name = "rattle_threads", path = "../rattle-threads")
```

Add `"@rattle_threads//:threads"` to the target’s `deps`. Import `threads::{Pool, each_chunk, map, together, try_map}` as needed. The library depends on Rattle’s standard library and uses the default proof configuration.

## Operations

| Call | Behavior |
| --- | --- |
| `Pool::new(n)` | Store a caller-inclusive budget. Construction starts no threads. |
| `pool.threads()` | Return the normalized budget, `max(n, 1)`. |
| `pool.join(left, right)` | Consume two independent closures and return their answers in argument order. The answer types may differ. |
| `pool.try_join(left, right)` | Consume two callbacks returning `Result` with the same error type. Both run. Return `Ok((a, b))` when both succeed, otherwise the leftmost error. Use `join` to retain both errors. |
| `map(n, &items, &f)` | Return one answer for each input in input order. Empty input calls no callbacks. |
| `try_map(n, &items, &f)` | Run `f(&item) -> Result<U, E>` once per item. Return `Ok(Vec<U>)` in input order or `Err((index, error))` for the lowest failing index, starting at zero. Empty input returns an empty vector. |
| `each_chunk(n, &mut items, width, &f)` | Call `f(chunk_number, part)` on disjoint, consecutive chunks. Numbers start at zero. The last chunk may be short. The caller must supply a positive width. |
| `together(n, &work)` | Run `work()` a total of `max(n, 1)` times, including once on the caller. The caller takes back unclaimed work before returning. |

### Find the first rejected item (unreleased)

The [fee example](examples/try_map.rt) tries two fees against the same borrowed balances. For the second fee, accounts 1 and 2 both fall short. The result always identifies account 1, whichever callback finishes first.

```sh
./run examples/try_map.rt
```

```text
remaining balances in cents [800, 100, 50, 600]
account 1 needs 300 more cents
```

`try_map` uses `map` to finish all callbacks before scanning their answers in order. This takes storage proportional to the input length. On failure it drops the successes and every other error before returning. Use `map` directly to keep each `Result`. Neither operation rolls back callback side effects.

### Scheduling and lifetime

Zero and one both select serial execution. A serial join runs left then right. At larger budgets, a join exposes exactly two jobs. Their completion order is unspecified. Code inside a callback must be able to finish without waiting for its peer to start.

The budget applies to each call. Calls share a process-wide board of work. Helpers are started on demand and may remain asleep until the program exits. A system refusal to create a thread leaves more work to the caller. `threads()` reports the requested capacity after normalization. It cannot measure actual OS threads. Nested and concurrent calls share helpers and have no isolation or combined thread cap. Choose realistic budgets, especially for `together`, which prepares one work item per extra slot.

Callbacks must not panic. For joins, this applies to dropping either closure, either answer and any error. For `map` and `try_map`, dropping an output or error must also be non-panicking. Use `Result` to report expected failures. A returned error does not cancel its peer. The library offers no panic recovery or isolation for a panicking task.

## Compare two transformations

The [Tensor example](examples/tensor/main.rt) computes two signed log
determinants with `try_join`. One transformation preserves orientation
and the other reverses it. Both have determinant magnitude 6. The example
checks the same answer with budgets of one, two and four.

```sh
./examples/tensor/run.sh ../rattle-tensor ../rattle-linear-algebra
```

Use a [Tensor checkout with `slogdet`](https://github.com/alexvresearch/rattle-tensor/tree/639845044e64bbd578530d1d1bb01fb48f16505b)
and [Linear Algebra 0.2.1](https://github.com/alexvresearch/rattle-linear-algebra/tree/v0.2.1).
The two calls use the public Tensor API. Tensor keeps its own internal
scheduling for operations that use workers.

## What the checks cover

| Command | Scope |
| --- | --- |
| `./run prove` | Check the three Bazel library targets with AnTT. |
| `./run test` | Compile and execute the [worker](crew/tests/main.rt), [chunk](pieces/tests/main.rt), [owned join](tests/main.rt), [fallible join](tests/fallible.rt) and [fallible map](tests/try_map.rt) tests. |
| `./run check` | Run the tests, top-level examples and proofs. |

The proofs check how the board returns unclaimed work and how callbacks transform each chunk. They relate ordered map outputs and each join result to their callback contracts. All four `Pool` methods and `try_map` rule out panics under their stated preconditions. The fallible join requires the left callback to have succeeded whenever the right error is selected. For a `try_map` error at index `i`, the proof accounts for every callback result, with exactly `i` successes before the selected error. No proof of scheduling fairness, progress or thread creation follows from these postconditions.

The runtime programs are built separately with `--unproved -O3`. Tests count callback invocations and drops, check nested and concurrent calls, and keep owned answers across repeated joins. These are runtime observations.

## Sources and license

The worker and chunk crates come from [Rattle Tensor](https://github.com/alexvresearch/rattle-tensor/tree/44dd715afc12b9a76c7b6d2dac240fa66396bab7) with renamed imports. The owned join adapts [Rattle Parallel](https://github.com/alexvresearch/rattle-parallel/tree/9007e32443267dd6693ad1414f5234564f087667) to two singleton chunks. The chunk contract includes material adapted from `examples/chunks` in [Rattle](https://github.com/anthropics/rattle), copyright 2026 Anthropic PBC. The original notices are retained.

Copyright 2026 alexvresearch. Licensed under the [Apache License 2.0](LICENSE).

## Next steps

Measure nested work and contention on real matrix products. Check isolation, cleanup and panic behavior before considering a change to another library’s scheduler.
