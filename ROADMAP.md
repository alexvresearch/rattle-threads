# Roadmap

The references are `std::thread::scope` and Rayon.

## Released in 0.1.1

| Part | Supported | Limits |
| --- | --- | --- |
| Pool | Workers for the whole program, a budget for each pool, the number of processors | No separate groups of workers, no names or pinning |
| Loops | Over slices, vectors and ranges of `usize`, by reference, by value and in place | No chains such as `par_iter().filter()` |
| Reductions | `map_reduce`, `fold_chunks` | |
| Chunks | Fixed widths, and ranges by cost | |
| Jobs | `join`, `join_all`, scopes with handles | A job can't start more jobs in the scope it belongs to, but it can open its own |
| Errors | The first in order | All work runs, even after an error |

It runs on x86-64 Linux.

## On main (unreleased)

[`WorkerGroup`](examples/group.rt) starts dedicated scoped workers with
logical labels, cooperative shutdown and cleanup on start refusal. Shared
pool budgets still apply only to the shared workers. OS naming and affinity
remain outside this API. Explicit shutdown and refused starts account
for [every original handle](specs/Joining.antt) on return. Each group of a
scope has [its own number](examples/apart/src/lib.rt), and so does its stop
flag. An ordinary drop joins the same workers but can't state their outcomes.

`Pool::filter_owned` evaluates a predicate on the pool and moves matching
items into a new vector on the caller. The output size comes from a count
of the decisions.

`scope.jobs()` accounts for every job of a [group](examples/jobs.rt),
including those whose handles were dropped. Jobs outside a group are
still only counted by tests.

`threads::join_handles` consumes handles of one type and returns answers
in the supplied order. Handles can outlive the scope that started the jobs.

`Handle::join_with` collects a scoped job and the result of a caller-local
closure. Both can borrow, and the local closure can use data that cannot
move to a worker.

`try_join_all_until_error` waits for a window of up to `pool.threads()`
jobs before starting the next one. On failure it reports the first error
in job order and drops all jobs in later windows.

`try_map_until_error` and `try_map_in_place_until_error` skip later windows
after a failure. The [balance example](examples/try_map_until_error.rt)
keeps the original balances if any deduction fails.

`find_index`, `any` and `all` share a cutoff to skip later items in the
current window and skip all subsequent windows.
The [search example](examples/search.rt) finds the first high sample.

`Pool::filter_map` and `Pool::filter_owned` write parallel decisions into
one vector. The caller counts matches, requests space for exactly that
many items and collects them in order. For large batches,
[`Pool::compact`](examples/compact.rt) can count and pack stored decisions
in parallel and move the results into checked, disjoint output slices.

`Pool::for_callers` plans shared helper capacity for a known number of callers.
It does not enforce a process limit.

`Pool::generate` writes directly into a fresh vector for indices starting
at zero. The result needs no initial values. The parallel paths of
`Pool::map`, `Pool::map_range`, `Pool::map_owned` and `Pool::zip_map` use this
same storage. Owned inputs move into batches with matching output slices.

`Pool::fill_by_index` writes directly into an initialized output slice. Use it when
you can reuse storage for the results of an indexed loop.

`Pool::zip_map` pairs two borrowed slices by index. If their lengths differ,
it reports both lengths without mapping a prefix.

## Next

1. Use it in [Rattle Parallel](https://github.com/alexvresearch/rattle-parallel) and [Rattle Tensor](https://github.com/alexvresearch/rattle-tensor), which have their own workers so far.
2. Jobs that start more jobs in the same scope.
3. Sorting. Until then, Rattle Parallel has it.
