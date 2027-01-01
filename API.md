# API reference

Import from `threads`. The [guide](docs/README.md) helps to choose a call.

Calls are methods of `Pool` unless otherwise marked. A callback gets borrowed data unless noted, and is itself
passed by value. A pool operation waits for its work. A dedicated worker group can remain active across calls.

## Choose an indexed output

The [quick start at v0.1.1](https://github.com/alexvresearch/rattle-threads/blob/v0.1.1/examples/loops.rt)
prices one order with `map_range`. Calls marked **main, unreleased** here
or in their section headings require a main checkout. Unmarked calls are
available in [v0.1.1](https://github.com/alexvresearch/rattle-threads/blob/v0.1.1/API.md).

| Call | Availability | Callback index | Storage on return | Empty input |
| --- | --- | --- | --- | --- |
| `map_range(start..end, f)` | v0.1.1 and main | `start + i` | Fresh vector in range order | Empty vector if `end <= start` |
| `generate(len, f)` | main, unreleased | `i` from zero | Fresh vector of length `len` | Empty vector |
| `fill_by_index(&mut output, f)` | main, unreleased | `i` from zero within this slice | Replaces existing values in place | No writes |

All three skip the callback for empty input. Calls can run in any order.
For `fill_by_index`, pass initialized elements. Spare capacity in an empty
vector supplies no elements. Each replacement drops the old value.
The callback and drops must be safe to run without panicking.

On main, [reuse a buffer for two orders](examples/fill_by_index.rt) or
[number only the selected rows](examples/labels/README.md). The latter
shows how to validate an offset and count before changing any rows.

## The pool

| Call | Result |
| --- | --- |
| `Pool::new(threads)` | A budget that includes the caller. Zero means one. This starts no threads. |
| `Pool::for_callers(total, callers)` (main, unreleased) | `None` for zero callers or more callers than slots. Otherwise `Some(pool)` with `pool.threads() == total - callers + 1`. Starts no threads. [Sizing shared workers](docs/README.md#choose-a-budget) |
| `Pool::available()` | One thread for each processor that this one may use, or one if the system doesn't say. A container's processor quota isn't counted. |
| `pool.threads()` | The budget, at least one. |

## Dedicated worker groups (main, unreleased)

Use [`WorkerGroup`](examples/group.rt) inside `std::thread::scope` for
workers that must stay separate from the shared pool. Each successful
start creates a dedicated thread for one callback. The group owns its
handles and stop flag. Two groups with identical labels remain separate,
and each has [its own number](examples/apart/src/lib.rt).
There is no shared queue, automatic thread limit or promise of CPU affinity.

| Call | Result |
| --- | --- |
| `Groups::new(scope)` | Opens groups in this scope and numbers them from zero. Make one for each scope. |
| `groups.open(name)` | An empty `WorkerGroup`, or `None` if the name is empty, exceeds 63 UTF-8 bytes or contains NUL. The name is a callback label. The plain Rattle runtime ignores OS thread names. |
| `group.start(work)` | `Ok(index)` for a new worker. The callback receives the label, its zero-based index and a borrowed `Stop`. A refused start drops that callback, closes the group, signals earlier workers and returns `Err(number_joined)`. Starting on a closed group returns `Err(0)`. |
| `group.number()`, `stop.group()` | The number of the group, and of the group that a worker's flag stops. |
| `group.shutdown()` | Closes the group, signals all its workers and waits for their callbacks. Returns the number joined, including those that had already finished. Repeated calls return zero. |

A worker can borrow values that live through the enclosing scope. For
long-running work, call `stop.is_set()` between units of work and return
when it is true. Workers can't set the flag. Only the caller joins the group.
The termination proof for `shutdown` covers groups with no workers left,
including repeat calls after a completed shutdown. An ordinary drop also
calls `shutdown`. A blocking callback can prevent
shutdown, drop or cleanup after a refused start from returning. Avoid
waiting for another worker whose creation could fail. A refused start can
drop values captured by the callback before earlier workers get the stop
signal. Their destructors must be able to finish without waiting for those
workers. The enclosing standard scope manages thread teardown.

On success, the [start contract](specs/Registration.antt) ties the new
handle to its callback, label and index. When a start returns `Err` or
shutdown returns, the [join contract](specs/Joining.antt) accounts for
every handle the group owned on entry. For example, if a third start
fails, `Err(2)` comes with proof of both earlier workers’ outcomes.
Callers receive only the count at runtime. An ordinary drop calls
shutdown internally but does not expose those outcomes in its contract.
A successful join does not guarantee that thread-local destructors
have finished.

## Loops

| Call | Result |
| --- | --- |
| `map(&items, f)` | `Vec` of `f(&item)`, in item order. |
| `zip_map(&left, &right, f)` (main, unreleased) | `Ok(Vec)` of `f(&left[i], &right[i])` in index order. The item types may differ. Unequal lengths return `Err(LengthMismatch { left, right })` with both lengths before any callback. Two empty slices give an empty vector. |
| `filter_owned(items, keep)` (main, unreleased) | Consumes a vector, calls `keep(&item)` once per item, and returns the matching items in order. Drops rejected items. Empty input and no matches give an empty vector. |
| `filter_map(&items, f)` (main, unreleased) | Calls `f(&item)` once per item. Returns a vector of the values inside `Some` in input order, skipping `None`. Empty input and no matches both give an empty vector. |
| `filter_map_compact(&items, f)` (main, unreleased) | Maps each item to one optional result and collects the `Some` values in input order. Workers can pack matches in parallel. Empty input and no matches both give an empty vector. |
| `compact(decisions)` (main, unreleased) | Consumes a `Vec<Option<U>>`. Moves the values inside `Some` into a vector in input order. Empty and all-`None` inputs both give an empty vector. |
| `map_owned(items, f)` | Moves each item into its call. Returns the results in input order. |
| `map_range(start..end, f)` | `Vec` of `f(index)`, in order. A range that ends before it starts is empty. |
| `generate(len, f)` (main, unreleased) | Returns a fresh vector with `f(i)` at each index in `0..len`. Writes directly into the final storage. Zero length makes no calls. |
| `fill_by_index(&mut output, f)` (main, unreleased) | Replaces each `output[i]` with `f(i)` directly. Indices start at zero within the supplied slice. An empty slice makes no calls. |
| `each(&items, f)`, `each_mut(&mut items, f)`, `each_index(start..end, f)` | Calls `f` once for each, in any order. |
| `map_reduce(&items, f, combine)` | `Some` of all the `f(&item)`, combined in item order. `None` for no items. |

On main (unreleased), `Pool::map`, `Pool::map_owned` and `Pool::map_range`
write parallel results directly into the final vector. Callbacks can run in
any order. For `start..end`, output position `i` holds the result for
`start + i`. All three keep the serial loop with a budget of one or fewer
than two results.

On main, use [`map_owned`](examples/loops.rt) when the callback needs ownership.
The parallel path still splits the input into batches. Each batch gets
a disjoint slice of the final vector with one slot per input. The proof
checks that every slot holds its corresponding result before conversion
to a vector. The [tests](tests/direct_maps.rt) count calls and drops for
each input and output. As with `map`, progress depends on the scheduler.

Use [`filter_owned`](examples/filter_owned.rt) to keep the original values
without cloning. Items must implement `Sync` and `Drop`. Workers borrow
the items and return one boolean per input. Calls can finish in any order.
The caller counts the matches, requests that many slots for a new vector
and moves the selected items into it. The input storage stays live during
collection. The allocator may provide more capacity than requested.

Use [`filter_map`](examples/filter_map.rt) when skipped items are expected.
Callbacks can run in any order. As with `filter_owned`, parallel workers
write directly into one ordered vector of decisions. The caller counts
the `Some` entries, requests that many slots for the result and moves
the matches into it. This adds a scan of the decisions without repeating
the callback. The allocator can provide extra capacity.
The input remains borrowed. As with `map`, the proof establishes the result
on return under the callback and drop preconditions. It does not establish
termination or track callback side effects.

For a large input, [`pool.filter_map_compact(&items, f)`](examples/filter_map_compact.rt)
combines `map` and `compact`. If you already have a vector of decisions,
use [`pool.compact(decisions)`](examples/compact.rt) directly. Values
must implement `Send` and `Drop`.

For *n* inputs, `filter_map_compact` stores *n* decisions before collection.
The proof pairs each input with a decision satisfying the callback contract.
If *k* decisions are `Some`, the result contains exactly those *k* values
in order, with *k* at most *n*. The final vector requests *k* slots.
On the parallel path, temporary partition vectors also request *k* value
slots in total. These counts exclude scheduler storage and allocator
overhead. [Tests](tests/filter_map_compact.rt) count callback invocations
and drops. Callback side effects lie outside the result proof.

Workers count and pack the matches in each partition. The caller sums the
counts and requests one slot per match. Workers move the packed values
into disjoint slices at offsets determined by the earlier counts. An
empty partition takes no slots. The allocator can provide extra capacity.

The extra scheduling and temporary vectors can cost more than they save
on small batches. Start with `filter_map` and measure your workload before
switching. With a budget of one or fewer than two decisions, `compact`
uses the same serial collection loop as `filter_map`. Its `total_if` contract
guarantees termination in both cases. The parallel path depends on
scheduler progress.

The [print example](examples/zip_map.rt) uses `zip_map` to pair weighted
batches with rates. `zip_map` checks lengths before calling `map_range`,
so parallel results go directly into the final vector. The callback must
accept corresponding pairs only when the lengths match. Calls may run
in any order. The proof relates each output to its input pair and checks
both lengths on error. Like `map_range`, `zip_map` uses shared workers and
has no proof of termination. The [tests](tests/zip_map.rt) count calls and
drops per index and check for zero calls on a mismatch.

`map_reduce` groups neighbors, and the budget decides how. If `(a + b) + c` isn't
`a + (b + c)`, as with floats, then the result can depend on the budget. Use `fold_chunks`
when it mustn't.

## Search (main, unreleased)

| Call | Result | Empty slice |
| --- | --- | --- |
| `find_index(&items, f)` | `Some(i)` for the lowest index where `f(&items[i])` is true, or `None`. Indices start at zero within the supplied slice. | `None` |
| `any(&items, f)` | Whether at least one item passes. | `false` |
| `all(&items, f)` | Whether every item passes. | `true` |

With a budget of one, the search stops at the first decisive item. Larger
budgets test consecutive windows of up to 1,024 items. When a worker finds
a match (a failed test for `all`), it lowers a shared cutoff so other workers
can skip later items in that window. Calls already in progress finish.
The caller checks votes in input order and starts no further window after
a decisive result.

Each index through the decisive item is tested exactly once. Up to 1,023
later items in its window may also be tested, each at most once. With no
decisive item, every index is tested once. Calls within a window may finish
in any order. Use a predicate whose answer is independent of call order.
Use `each` or `map` for work that must run on the entire slice.

## Chunks

Chunks lie side by side, and the last one may be shorter.

| Call | Result |
| --- | --- |
| `map_chunks(&items, width, f)` | `Vec` of `f(part)`, in order. |
| `fold_chunks(&items, width, initial, summarize, merge)` | Runs `summarize(part)` in parallel, then `merge(total, summary)` on the caller from left to right. The budget makes no difference to the result. |
| `each_chunk(&mut items, width, f)` | Calls `f(number, part)`. The width can't be zero. |
| `map_chunks_mut(&mut items, width, f)` | `Vec` of `f(start, part)`, where `start` is the chunk's place in `items`. |
| `weighted_chunks(&costs)` | `Some` of up to `threads()` ranges `(start, end)` with fair shares of the costs, or `None` if their sum is above `usize::MAX`. |

Except for `each_chunk`, a width of zero means one.

## Jobs

| Call | Result |
| --- | --- |
| `join(left, right)` | Both results. The closures may be of different types. |
| `join_all(jobs)` | The results of a `Vec` of closures of one type, in order. |
| `scope(f)` | Calls `f(scope)`, and returns its result once every job of the scope is done. |
| `scope.spawn(work)` | Starts a job, and gives a `Handle`. With a budget of one, the job runs at once. |
| `handle.join()` | The job's result. If no thread has begun the job, it runs here. |
| `handle.try_join()` | `Ok` of the result if it is there, or `Err` with the same handle to poll or join later. |
| `threads::join_handles(handles)` (main, unreleased) | Consumes a vector of handles of one type. Returns their answers in handle order, or an empty vector for no handles. |
| `handle.is_finished()` (main, unreleased) | Whether the job has returned, even if its answer was taken since. It never waits. |
| `scope.jobs()` (main, unreleased) | A group of jobs that share a closure type. |
| `group.spawn(work)` | Starts a job as `scope.spawn` does, and remembers it. |
| `group.finish()` | Returns the number of jobs once all of them are done, also those whose handles were dropped. |
| `handle.join_with(caller)` (main, unreleased) | Runs `caller()` here, then collects the job. Returns `(job_result, caller_result)`. |
| `together(work)` | Calls `work()` `threads()` times in all, on as many threads as come. |

Only the scope owner submits jobs through its mutable reference.
Jobs can return child IDs for the owner to submit or open a fresh scope.
See [jobs that discover more jobs](docs/README.md#jobs-that-discover-more-jobs).

A handle can also be joined after its scope. Its type is `Handle<Answer<F, T>>`, where `F` is
the closure, so leave the type out. A pending poll reports what it saw
under the lock. The answer can arrive before you get the handle back.
For a job that returns an option, `Ok(None)` is a completed answer.

Use [`threads::join_handles`](examples/join_handles.rt) for jobs already
spawned in a loop. You can pass handles returned by a pending `try_join`.
This free function visits the handles in vector order, takes each ready
answer and explicitly joins each pending job. It submits no new work.
A join may run the job here or wait for whoever took it. Keep jobs
independent, since an earlier join can delay all later ones. There is no
termination guarantee.

[`join_with`](examples/join_with.rt) consumes the handle. The caller's
closure and its result can stay local to this thread and require no `Send`
bound. The closure runs even when the job is ready. If the job is still
pending afterwards, the caller runs it or waits for the worker that took it.
Keep the two tasks independent. With a budget of one, `spawn` completes
before the caller's closure starts.

### Groups of jobs (main, unreleased)

Use a [group](examples/jobs.rt) when you want all of a kind of job done at some
point inside the scope, and don't want to keep handles. `finish` first runs what
the scope still has on offer, then waits for each job of the group. A group
borrows the scope, so finish or drop it before you use the scope again, and use
one for each closure type. It holds a record of every job until then, even of
those you joined. Don't call `finish` while a job of the scope waits for
something that this thread does afterwards.

### Discovery (main, unreleased)

Use [`threads::Discovery`](examples/task_tree.rt) to check the IDs in a
single owner's queue. Each ID can move from unseen to pending, claimed
and complete, in that order. Methods that return `false` leave the
tracker unchanged.

| Call | Result |
| --- | --- |
| `Discovery::new(limit, root)` | `Some` with just the root pending if `root < limit`, otherwise `None`. |
| `claim(id)` | Marks a pending job claimed. Submit it only on success. |
| `discover(parent, child)` | Registers an unseen child of a claimed parent. Queue the child only on success. |
| `complete(id)` | Retires a claimed job. Call after joining it and registering its children. |
| `try_close()` | Returns `false` while any pending or claimed job remains. Otherwise seals the tracker and returns `true`, including on subsequent calls. |

Invalid IDs, repeated transitions and registrations after close return
`false`. The tracker uses one byte per possible ID plus fixed overhead.
Creation and close take at most linear time in the limit. Individual
job transitions take constant time. The tracker does no scheduling,
joining or waiting. The owner must associate each ID with the right job.

## Errors

| Call | Result |
| --- | --- |
| `try_join(left, right)` | `Ok` of both, or the error, the left one if there are two. |
| `try_join_all(jobs)` | `Ok` of all in order, or `Err((index, error))`. |
| `try_map(&items, f)` | The same, for each item. |
| `try_map_in_place(&mut items, f)` | Replaces a `Vec` if every call succeeds. On an error it leaves the vector as it was. |

The calls above run all work even after an error. The lowest index wins.

### Skip later windows on error (main, unreleased)

| Call | Result |
| --- | --- |
| `try_join_all_until_error(jobs)` | `Ok(values)` in job order or `Err((index, error))` for the lowest failing index. An empty job vector gives an empty result vector. |
| `try_map_until_error(&items, f)` | `Ok(values)` in input order or `Err((index, error))` for the lowest failing index in the slice. Empty input gives an empty vector. |
| `try_map_in_place_until_error(&mut items, f)` | `Ok(())` after replacing the entire vector or the same indexed error with the vector unchanged. |

The batch call takes a vector of one-shot closures of the same type. It
submits up to `pool.threads()` jobs at a time and waits for the entire
window before checking its answers. On failure it drops jobs in later windows
without calling them, along with every successful value and every other
error. Jobs in the failed window can run in any order. At a budget of one,
the first failure stops the batch immediately. Job effects are permanent.

The two map methods run one window at a time, like [search](#search-main-unreleased).
A budget of one stops at the first failure. Larger budgets run the entire
current window of up to 1,024 items, even if its first item fails. Later
windows never start after an error. Callbacks within a window may run in
any order. On failure the caller discards all proposed values and every
other error. The in-place method can replace the allocation on success.
It cannot undo callback side effects.

## Rules for callbacks

- They must not panic. A proved caller has to show it. In an unproved program a panic ends the program.
- One callback must not wait for another to start. With a budget of one, they run one after the other.
- They can call the pool again.
