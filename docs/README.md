# Guide

- [Choose a call](#choose-a-call)
- [Choose a budget](#choose-a-budget)
- [Start jobs in a scope](#start-jobs-in-a-scope)
- [Uneven work](#uneven-work)
- [Calls inside calls](#calls-inside-calls)
- [Add it to a project](install.md)
- [All calls](../API.md)

## Choose a call

| You have | Use |
| --- | --- |
| Dedicated threads that should stop together | [`WorkerGroup`](../examples/group.rt) (main, unreleased) |
| A threshold to check or the first item that crosses it | [`find_index`, `any`, `all`](../examples/search.rt) (main, unreleased) |
| An owned vector to filter without cloning | [`filter_owned`](../examples/filter_owned.rt) (main, unreleased) |
| Parallel collection of matches from a large slice | [`filter_map_compact`](../examples/filter_map_compact.rt) (main, unreleased) |
| Collect an existing large batch of optional results | [`compact`](../examples/compact.rt) (main, unreleased) |
| A slice with only some items of interest | [`filter_map`](../examples/filter_map.rt) (main, unreleased) |
| Prices and quantities that must have matching lengths | [`zip_map`](../tests/zip_map.rt) (main, unreleased) |
| The same work for each item or index | `map`, `map_owned`, `map_range` |
| A fresh vector of indexed results | [`generate`](../examples/generate.rt) (main, unreleased) |
| An output slice to reuse for indexed results | `fill_by_index` (main, unreleased) |
| Items to change | `each_mut` |
| One result from many items | `map_reduce`, or `fold_chunks` if the order of rounding matters |
| Work that needs a buffer or a neighbor | `map_chunks`, `map_chunks_mut`, `each_chunk` |
| Two different things to do | `join` |
| Several different things, or a number that you only learn as you go | `scope` |
| A scoped job and independent work to do here | [`handle.join_with`](../examples/join_with.rt) (main, unreleased) |
| Jobs started in a loop that nobody joins | [`scope.jobs`](../examples/jobs.rt) (main, unreleased) |
| A list of closures that own their data | `join_all` |
| Work that must run in full even after an error | `try_map`, `try_map_in_place`, `try_join`, `try_join_all` |
| A batch that can drop unstarted jobs after an error | [`try_join_all_until_error`](../examples/try_join_all_until_error.rt) (main, unreleased) |
| A fallible map that can skip later work | [`try_map_until_error`, `try_map_in_place_until_error`](../examples/try_map_until_error.rt) (main, unreleased) |

The [order example](../examples/try_join_all_until_error.rt) submits two
jobs at a time. An invalid quantity in the first pair skips the remaining
orders. Use `try_join_all` when each job must run, for example to record
an audit entry for every order.

The [balance example](../examples/try_map_until_error.rt) checks whether
each account can pay a fee. The first insufficient balance leaves the whole
vector unchanged. Later accounts in the same window can still be checked.
Keep external side effects such as posting the payments outside the
callback and perform them only after the update succeeds.

Use [search](../API.md#search-main-unreleased) when only the first match
or a yes or no answer matters. The lowest matching index wins even if a
later item finishes first. Search can skip items even within the current
window, so predicates should not be responsible for recording every reading.

To keep complete recordings, pass their vector to
[`filter_owned`](../examples/filter_owned.rt). The predicate borrows each
recording. The caller moves matching recordings into the result in order,
so their sample buffers need no copies.

The [sensor example](../examples/filter_map.rt) uses `filter_map` to turn
readings at or above a threshold into alerts. Return `Some` with the value
to keep and `None` to skip a reading. Repeated sensor IDs keep their
relative order. Use `try_map` instead if an invalid reading should fail
the batch.

Use `generate(len, f)` to build a fresh vector. The pool divides its storage
into disjoint slices. It fills them in any order and returns the vector only
when every slot holds a result. The [sample windows](../examples/generate.rt)
are vectors themselves, so each can move directly into its place without a
placeholder or a copy. Like other loops, this can block if a callback blocks.

When you already have room for the answers, pass an initialized slice to
`fill_by_index`. Workers replace the old values in disjoint chunks, skipping
the temporary result vectors and final join. Calls may run in any order.
The [example](../examples/fill_by_index.rt) reuses one buffer to price two orders.

The loops hand out items in batches, about eight per thread, so cheap work per item is fine.
Very little work in total isn't worth a second thread. The [benchmarks](../benches/README.md)
show where that lies.

## Choose a budget

[Dedicated worker groups](../API.md#dedicated-worker-groups-main-unreleased)
start one thread per successful call to `start`. Count these separately
from the shared pool. The [meter example](../examples/group.rt) handles
a refused start without submitting work to another group.

`Pool::new(4)` means the caller and up to three helpers. The helpers belong to the
whole program. They start when a call first needs them, wait between calls, and serve every
pool. If two threads call a pool of four at the same time, they share the same three helpers.

`Pool::available()` asks the system how many processors this thread may use. In a container
with a processor quota, set the number yourself.

On main (unreleased), use `Pool::for_callers(total, callers)` when several
request handlers can run at once. For a container with six CPU slots and four
simultaneous callers, `Pool::for_callers(6, 4)` gives a pool with
`threads() == 3`. Each call counts its own caller and can ask for the same
two shared helpers. When callers fill every slot, each call has a budget of
one. Zero callers or more callers than slots give `None`. Reduce simultaneous
requests before retrying if they exceed the budget.

This calculation starts no threads and reserves no CPUs. It cannot limit
other pools or stop additional callers. If a helper fails to start, the
caller can take the remaining work. Keep tasks independent so a caller
can run them one after another. The [two-caller example](../examples/for_callers.rt)
checks both batches against their expected prices.

Shared helpers can fail to start. Those that did start keep serving,
the caller runs what nobody took, and a later call that wants more helpers
tries again. So a limit on processes or memory costs speed and changes no
answer. A [test](../tests/refusal/run.sh) refuses starts in a copy of the
library, with no helper at all and then with one, and compares the invoices
of four simultaneous callers with serial results. If you need to know that
the threads are there, check the limits of the container before you start.

In a scope, the budget says how many threads are kept ready. If another call has started
more, those may take the scope's jobs too.

The result never depends on how many threads there really were. Only `map_reduce` looks at the
budget, and only its grouping changes.

## Start jobs in a scope

```rust
use threads::Pool;

fn main() {
    let page = String::from("salt tin rope tin salt tin");
    let pool = Pool::new(4);
    let (words, longest, tins) = pool.scope(|scope| {
        let words = scope.spawn(|| page.split(' ').count());
        let longest = scope.spawn(|| page.split(' ').map(|word| word.len()).max());
        let tins = scope.spawn(|| page.replace("tin", "TIN"));
        (words.join(), longest.join(), tins.join())
    });
    println!("{words} words, longest {longest:?}");
    println!("{tins}");
}
```

Jobs can borrow anything that outlives the scope. A job that you don't join still runs before
the scope ends. To look for a result without waiting, use `try_join`, which gives the handle
back if there is none yet.

To wait inside the scope for jobs that you keep no handles of, start them
through [`scope.jobs()`](../examples/jobs.rt) and call `finish` on it.

Use `join_with` on that handle when you have another task for this thread.
The [sensor example](../examples/join_with.rt) starts a peak calculation
and records alerts from a second channel on the caller. The returned pair
puts the peak first regardless of completion order. The job can already be
finished, so neither task should rely on the other starting.

### Jobs that discover more jobs

In the [package example](../examples/task_tree.rt), two root jobs each
open a fresh scope. Within each scope one owner holds the mutable scope
reference. Workers sum file sizes and return dependency IDs. The owner
joins a batch, marks newly discovered packages and submits the next
batch in that same scope. Marking packages when queued stops a shared
dependency or a cycle from charging twice. The owner exits only when
both the batch and the pending list are empty.

The example uses [`Discovery`](../API.md#discovery-main-unreleased)
on main. Start with the root in the queue. Claim each ID before
submitting its job. Join the job, register its newly found children
and only then mark it complete. A parent stays claimed while its owner
processes its answer. Even if the queue is empty, `try_close` will
reject closure until all these parents are complete. The tracker
checks ID transitions. It cannot see a handle or tell when a job ran.

This bounds each owner's batch to `pool.threads()` handles and avoids
a recursive call per dependency. The pending list and visited flags can
grow with the catalog. A joined job can also leave an offer on the board
until a helper takes it or the scope closes. Keep callbacks independent
so the owner can run them when helper starts fail.

A worker cannot take its parent's mutable scope reference and spawn
directly. If a worker needs its own local children, call `pool.scope`
inside the worker. Its children finish before the inner call returns.
The [tree test](../tests/task_tree.rt) checks that order and collects
root answers after the outer scope returns.

## Uneven work

The threads take batches as they get free, so a slow item holds up only its own batch. If a few
rows cost far more than the rest and you know the costs, plan with `weighted_chunks` and run one
job for each range with `join_all`. It cuts where each range has reached its share of what is
left. A single expensive row stays whole.

The [example](../examples/weighted_chunks.rt) splits a graph by its edges.

## Calls inside calls

A callback can use the pool too. While a caller has work that nobody took, it does that work
itself, so calls inside calls don't run out of threads.

What can still hang is a callback that waits for something only another callback does, for
example on a lock or a barrier. Neither the types nor the proofs stop you from that.
