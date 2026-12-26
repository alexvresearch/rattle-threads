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

Run independent jobs, transform a slice in order, fold chunk summaries, or update disjoint chunks in place and collect an answer from each one. A caller shares work with reusable helper threads on x86-64 Linux. Each operation waits for its callbacks to finish, so they can borrow local data.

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

From the library checkout, run [this example](examples/quickstart.rt) with Docker and the pinned Rattle image. The first run downloads the image. The program itself runs without network access.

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

Add `"@rattle_threads//:threads"` to the target’s `deps`. Import `threads::{Pool, each_chunk, fold_chunks, map, map_chunks_mut, together, try_map, try_map_in_place}` as needed. The library depends on Rattle’s standard library and uses the default proof configuration.

## Operations

| Call | Behavior |
| --- | --- |
| `Pool::new(n)` | Store a caller-inclusive budget. Construction starts no threads. |
| `pool.threads()` | Return the normalized budget, `max(n, 1)`. |
| `pool.weighted_chunks(&costs)` | Plan consecutive half-open index ranges for a batch of jobs. Return `None` if the costs sum to more than `usize::MAX`. |
| `pool.join(left, right)` | Consume two independent closures and return their answers in argument order. The answer types may differ. |
| `pool.try_join(left, right)` | Consume two callbacks returning `Result` with the same error type. Both run. Return `Ok((a, b))` when both succeed, otherwise the leftmost error. Use `join` to retain both errors. |
| `pool.try_join_all(jobs)` | Consume a vector of one-shot jobs. Return `Ok(Vec<U>)` in job order or `Err((index, error))` for the lowest failing index after every job finishes. |
| `map(n, &items, &f)` | Return one answer for each input in input order. Empty input calls no callbacks. |
| `try_map(n, &items, &f)` | Run `f(&item) -> Result<U, E>` once per item. Return `Ok(Vec<U>)` in input order or `Err((index, error))` for the lowest failing index, starting at zero. Empty input returns an empty vector. |
| `try_map_in_place(n, &mut items, &f)` | Replace a `Vec<T>` with the ordered results of `f(&T) -> Result<T, E>` and return `Ok(())` only if every call succeeds. On failure keep the originals and return the lowest failing index and its error. |
| `fold_chunks(n, &items, width, initial, &summarize, &merge)` | Summarize borrowed chunks in parallel and fold their answers from left to right. Width zero means one. |
| `each_chunk(n, &mut items, width, &f)` | Call `f(chunk_number, part)` on disjoint, consecutive chunks. Numbers start at zero. The last chunk may be short. The caller must supply a positive width. |
| `map_chunks_mut(n, &mut items, width, &f)` | Call `f(start, part)` on disjoint mutable chunks. Return one answer per chunk in slice order. Width zero means one. |
| `together(n, &work)` | Run `work()` a total of `max(n, 1)` times, including once on the caller. The caller takes back unclaimed work before returning. |

### Balance jobs with uneven costs (unreleased)

The [graph example](examples/weighted_chunks.rt) sums the scores of each node’s neighbors. One edge costs one addition. With three jobs, the first three nodes account for 16 of the 24 additions. Planning by edge count puts eight additions in each job. Both runs use `try_join_all` and produce the same answers in node order.

```sh
./run examples/weighted_chunks.rt
```

```text
neighbor sums [36, 18, 18, 4, 3, 10, 1, 2]
additions by row count [16, 6, 2]
additions by edge count [8, 8, 8]
```

Pass one `usize` cost per row. The result is `Some(Vec<(usize, usize)>)` with each pair giving `start..end`. These ranges cover every row once, in order. There are exactly `min(pool.threads(), costs.len())` nonempty ranges. An empty input gives an empty vector. A budget of zero normalizes to one. The method plans on the caller without starting workers. It checks the entire cost sum for overflow even with one slot.

For each range, divide the remaining cost by the remaining slots and round up. Take rows through the first one reaching that share, always leaving one row per later slot. The final range takes everything left. If the remaining costs are all zero, use the remaining row count to set the share and count each row as one. An expensive row stays whole and may take a range above the target. This greedy plan takes linear time and stores only the ranges. It gives no guarantee of an optimal split or faster execution.

### Give each job its own data (unreleased)

The [load sheet example](examples/try_join_all.rt) moves a list of packages into each job. Each job borrows a separate cell in the load sheet and writes the weight there. Vans 1 and 3 both exceed the limit. The caller gets van 1’s original list back and can read all four weights.

```sh
./run examples/try_join_all.rt
```

```text
van 1 exceeds 30 kg with packages [14, 19]
loads in kg [21, 33, 28, 38]
```

`try_join_all` accepts a `Vec<F>` of one closure type, such as the closures created by a loop. Each `F` implements `FnOnce() -> Result<U, E>`. Jobs, values and errors must be `Drop + Send`. Jobs can move out of their captures and need neither `Sync` nor `'static`. Use `try_join` for two different closure types or `try_map` for one shared callback on borrowed items.

The pool runs each job once, including jobs after a failure. Empty input succeeds with an empty vector. `try_join_all` scans the answers in order, starting at index zero. On failure it drops every other answer before returning the first error. Any changes jobs made through borrowed data remain visible. The pool can take another batch immediately. Storage grows linearly with the job count.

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

### Replace a whole batch or retry (unreleased)

The [packing example](examples/try_map_in_place.rt) converts order quantities to carton counts. Orders 1 and 2 cannot fill cartons of six exactly. The first attempt leaves all four quantities available for a retry with cartons of two.

```sh
./run examples/try_map_in_place.rt
```

```text
cartons of 6 leave 2 units over in order 1
units per order still [24, 20, 10, 36]
cartons of 2 per order [12, 10, 5, 18]
```

`try_map_in_place` passes the budget and a shared borrow of the originals to `try_map`. Every item gets one call, even after a rejection. Empty input succeeds without a call. The caller moves the completed vector into place on success, so the allocation and capacity may change. This takes extra storage proportional to the batch length and requires no `Clone`. A returned error leaves the original vector in place. Callback side effects, including changes through interior mutability, are outside this guarantee.

### Combine chunk summaries (unreleased)

The [outage example](examples/fold_chunks.rt) counts consecutive failed health checks. Each chunk reports its longest run and how many failures touch each end. A merge joins the trailing failures on the left to the leading failures on the right. This finds a run that spans three chunks.

```sh
./run examples/fold_chunks.rt
```

```text
longest outage 6 checks
```

`fold_chunks` borrows consecutive, nonempty slices of `max(width, 1)` items. Only the last can be shorter. The caller or a helper runs `summarize(&[T]) -> U` once per chunk. After all summaries return, the caller runs `merge(A, U) -> A` once per chunk, starting from `initial`. Empty input returns `initial` without either callback. The library stores one slice reference and one summary per chunk, plus scheduling data proportional to the chunk count.

The summary type `U` must be `Send`. The accumulator `A` can be a different type and stays on the caller. For a verified call, the summary callback must accept every nonempty slice up to the normalized width, and the merge callback must accept every accumulator and summary pair.

For three summaries `a`, `b` and `c`, the result is `merge(merge(merge(initial, a), b), c)`. This order holds even for non-associative merges. With deterministic callbacks, changing the worker budget leaves the answer unchanged. Changing the width can change the answer.

### Update a scan line and report clipped pixels (unreleased)

The [brightness example](examples/map_chunks_mut.rt) caps each pixel at 255. Each callback records the positions of the pixels it changed. The second chunk returns an empty list because all its pixels are already in range.

```sh
./run examples/map_chunks_mut.rt
```

```text
brightness [50, 255, 255, 100, 255, 120, 255]
clipped positions by chunk [[1, 2], [], [6]]
```

For seven pixels and a width of three, `map_chunks_mut` passes starting offsets 0, 3 and 6 with chunk lengths 3, 3 and 1. Offsets start at zero even when you pass a subslice. The callbacks can finish in any order. The returned vector follows increasing offsets. Empty input returns an empty vector without a call.

Use `each_chunk` when you need the chunk number and no answer. Use `map_chunks_mut` when you need the starting offset and an answer from each chunk. It borrows the input in place and stores one job and answer per chunk. Neither the elements nor the answers need to implement `Clone`. Mutations remain visible even if a callback returns an `Err` as its answer.

For a verified call, `f(start, part)` must accept any nonempty chunk of at most `max(width, 1)` elements with `start + part.len() <= items.len()`. The element type must be `Send`, the answer type `Drop + Send` and the shared callback `Sync`.

### Nest two matrix products (unreleased)

The [coffee order example](examples/nested_products.rt) multiplies two order matrices by the same recipe matrix. Each row gives one counter’s orders for espresso, cappuccino and latte. The two output columns give espresso shots and millilitres of milk.

```sh
./run examples/nested_products.rt
```

```text
morning [[7, 600], [8, 480], [4, 360]]
afternoon [[6, 720], [4, 120]]
```

`pool.join` runs the morning and afternoon products. Each product calls `map` on its rows with the same budget. At budgets of one, two and four, the example compares every entry against a sequential multiplication. It prints the result for four.

### Scheduling and lifetime

Thread budgets of zero and one select serial execution. Serial joins run in argument or vector order. At larger budgets, `join` and `try_join` expose exactly two jobs. A `try_join_all` batch shares the budget across the whole vector. Parallel jobs may finish in any order. Each callback must be able to finish without waiting for another job to start.

The budget applies to each call. Calls share a process-wide board of work. Helpers are started on demand and may remain asleep until the program exits. A system refusal to create a thread leaves more work to the caller. `threads()` reports the requested capacity after normalization. It cannot measure actual OS threads. Nested and concurrent calls share helpers and have no isolation or combined thread cap. Choose realistic budgets, especially for `together`, which prepares one work item per extra slot.

Callbacks must not panic. For joins, this applies to dropping each closure, answer and error. For `map`, `try_map`, `try_map_in_place`, `fold_chunks` and `map_chunks_mut`, dropping an output, error or summary must also be non-panicking. This includes dropping the originals when `try_map_in_place` succeeds. Use `Result` to report expected failures. A returned error does not cancel other jobs. On the pinned toolchain a panic aborts the process, even inside `std::panic::catch_unwind`. Cleanup and pool reuse after a panic are unavailable.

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
| `./run test` | Compile and execute the [worker](crew/tests/main.rt), [chunk](pieces/tests/main.rt), [owned join](tests/main.rt), [fallible join](tests/fallible.rt), [batch join](tests/try_join_all.rt), [weighted ranges](tests/weighted_chunks.rt), [fallible map](tests/try_map.rt), [batch replacement](tests/try_map_in_place.rt), [chunk fold](tests/fold_chunks.rt), [mutable chunk](tests/map_chunks_mut.rt) and [contention](tests/contention.rt) tests. |
| `./run check` | Run the tests, top-level examples and proofs. |

The proofs check how the board returns unclaimed work and how callbacks transform each chunk. They relate ordered map outputs and each join result to their callback contracts. All six `Pool` methods, `try_map`, `try_map_in_place`, `fold_chunks` and `map_chunks_mut` rule out panics under their stated preconditions.

For `try_join`, the left callback must have succeeded whenever the right error is selected. For a `try_join_all`, `try_map` or `try_map_in_place` error at index `i`, the proof accounts for every callback result, with exactly `i` successes before the selected error. For `try_map_in_place`, the proof also shows that a returned error preserves the original sequence and that success pairs each original with its replacement in order.

For `weighted_chunks`, the [contract](specs/Lib.antt) checks the sum against the machine limit, the range count, exact coverage and the stopping rule for every cut.

For `fold_chunks`, the proof connects the full partition of the input to one summary per chunk and a left fold of those summaries using both callback contracts. For `map_chunks_mut`, the [chunk contract](specs/Lib.antt) links every answer to the callback on its starting offset and the corresponding slice before and after mutation. The chunks cover the full input in order. No proof of scheduling fairness, progress or thread creation follows from these postconditions.

The runtime programs are built separately with `--unproved -O3`. Tests count callback invocations and drops, check nested and concurrent calls, and keep owned answers across repeated joins. These are runtime observations.

Run `./run tests/contention.rt` to exercise four callers sharing one pool with a budget of three. A barrier brings the callers together before each of 24 rounds. Each submits five row jobs with `try_join_all`. Each job uses `map` to compute three columns. Two callers succeed and the other two each reject two rows.

The test checks one call per row, ordered results tagged by caller and round, and the lowest failing index. It counts drops on return to check that only the returned rows or error remain live. The callers hold all four answers until everyone has recomputed their products with `map`. After releasing the answers, each caller checks that every row dropped exactly once.

Only callers wait at the barrier. The test checks result ownership and reuse after a returned error. It cannot guarantee which jobs overlap, which helpers run them, or how callers share resources.

## Sources and license

The worker and chunk crates come from [Rattle Tensor](https://github.com/alexvresearch/rattle-tensor/tree/44dd715afc12b9a76c7b6d2dac240fa66396bab7) with renamed imports. The owned join adapts [Rattle Parallel](https://github.com/alexvresearch/rattle-parallel/tree/9007e32443267dd6693ad1414f5234564f087667) to two singleton chunks. The chunk contract includes material adapted from `examples/chunks` in [Rattle](https://github.com/anthropics/rattle), copyright 2026 Anthropic PBC. The original notices are retained.

Copyright 2026 alexvresearch. Licensed under the [Apache License 2.0](LICENSE).

## Next steps

Measure larger nested matrix products under contention on a dedicated machine before considering a change to another library’s scheduler. Panic recovery would require a toolchain that supports unwinding.
