# Changelog

## Unreleased

- Treat zero width as one for both `each_chunk` entry points and
  `threads_loops::partition`, including for callers built without proofs.
- Check that a two-slot pool runs a callback on a helper thread.
  Clarify shared thread lifetime and callback termination limits.

## 0.2.0

- `scope.jobs()` groups jobs of one closure type. [`finish`](examples/jobs.rt) returns once all of them are done, and its [proof](CONTRIBUTING.md#jobs-that-nobody-joins) covers jobs whose handles were dropped.
- `handle.is_finished()` says whether a job has returned, without waiting.
- The closure given to `scope` can now take conditions about its own jobs, so generic code can start jobs in a scope and prove that they don't panic.
- The [scoped job proof](CONTRIBUTING.md#proof-coverage) carries the claim and publication through a successful poll and preserves both records on a pending poll.

- `Groups` opens [`WorkerGroup`s](examples/group.rt) and gives each its own number, which its workers' stop flag carries. This replaces `WorkerGroup::new`, which no release had.
- `WorkerGroup` starts dedicated scoped threads with checked group labels. Shutdown, drop and start refusal request a cooperative stop and join earlier workers. A successful start links the new handle to the submitted callback, label and index. The [proof](CONTRIBUTING.md#dedicated-group-shutdown) covers every original handle when shutdown returns or a start returns `Err`.

- [`Discovery`](examples/task_tree.rt) tracks pending, claimed and completed jobs for a scope owner and refuses to close while any registered work remains.

- `Pool::filter_map_compact` maps a borrowed slice and collects matches in order with parallel packing for large batches. `filter_map` keeps its serial collection step.

- `Pool::compact` collects stored `Some` values in order with optional parallel processing for large batches. `filter_map` keeps its existing serial collection step.

- `./run test` now also refuses worker starts in a temporary copy and compares the answers with serial execution.
- `threads::join_handles` collects existing scoped jobs in handle order, including handles retained after a pending poll.
- `Pool::map`, `Pool::map_owned`, `Pool::map_range` and `Pool::zip_map` now write parallel results into the final vector, avoiding a separate result vector per chunk.
- `Pool::generate` writes indexed results directly into a fresh vector, including values that cannot be copied.
- The [sensor example](examples/sensors/README.md) finds and lists alerts at three thread budgets using local Tensor, Linear Algebra, Compression and Sparse Matrices sources.
- `Pool::filter_owned` moves matching items into a new vector in input order and requests space for exactly the matches.
- `Handle::join_with` pairs a scoped job with work on the caller. A pending `try_join` now proves the entire handle model is preserved.
- `Pool::try_join_all_until_error` finishes the failing window and drops unstarted jobs. `try_join_all` still runs every job.
- `try_map_until_error` and `try_map_in_place_until_error` skip later windows after an error. The in-place method keeps the original vector on failure.
- `Pool::find_index`, `any` and `all` share a cutoff within each search window and skip later windows once the answer is known.
- `Pool::filter_map` keeps matching results from a borrowed slice in input order and requests space for exactly the matches. Both filters now write parallel decisions into one vector.
- `Pool::for_callers` checks a total budget and sizes the shared helper group for simultaneous callers.
- `Pool::zip_map` maps two slices in order and reports both lengths before any callback if they differ.
- `Pool::fill_by_index` writes indexed results straight into a caller's slice.
- Proofs now cover worker reservations, spin outcomes and the transfer of jobs and answers under the lock.
- The Tensor example now builds with the parallel loops crate.

## 0.1.1

- More is proved to end: the board, cutting a slice into parts, and the spins before a thread sleeps.
- The function that waits for a job now has a proved result.
- The contribution guide says why no proof covers that a call returns.

## 0.1.0

The first release.

- `Pool` with a budget, on workers that wait between calls.
- Loops over slices, vectors and ranges, with ordered results, and `map_reduce`.
- Chunks to read, fold or change, and ranges by cost.
- Scopes that start jobs of any kind, with a handle for each result.
- `join`, `join_all` and calls for work that can fail.
- It is proved that each result belongs to its input.

If you used `main` before: `map`, `try_map`, `try_map_in_place`, `fold_chunks`,
`map_chunks_mut`, `each_chunk` and `together` are now methods of `Pool`, and take their
callbacks by value. `map(4, &items, &f)` is `Pool::new(4).map(&items, f)`.
