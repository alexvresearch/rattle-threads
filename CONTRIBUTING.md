# Contributing to Rattle Threads

## Run the checks

Use Docker with Linux x86-64 and AVX2. On Apple silicon it runs under
translation. The [runner](run) pins the Rattle image and streams the source
into it. To use your own build of the compiler instead, set
[`RATTLE_SOURCE`](docs/install.md#use-a-compiler-that-you-built).

| Command | What it checks |
| --- | --- |
| `./run test` | Every call with several budgets, with drops, errors, nested calls and several callers |
| `./run test-optimized` | Same as `./run test`. Threads already runs these programs with `-O3`. |
| `./run prove` | The proofs of the whole library |
| `./run check` | Tests, examples and proofs |
| `./run benches/speed.rt` | [Times](benches/README.md) |

Tests, examples and benchmarks are built without proofs, and the compiler
prints a note about it. Check the exit status of `./run prove` for the library.
If it ends with `No space left on device`, Docker needs more free disk space.

## Where things are

| Crate | What it holds |
| --- | --- |
| [src](src/lib.rt) | `threads`, with every method of `Pool` |
| [loops](loops/src/lib.rt) | Loops, ranges and reductions, in batches |
| [pieces](pieces/src/lib.rt) | Disjoint parts of a slice, and who works on which |
| [crew](crew/src/lib.rt) | The waiting threads, the board where work is on offer, and [scopes](crew/src/scope.rt) |

## Change or add something

1. Write what it does in the crate's `specs` first.
2. A function that returns something or changes its arguments says so in a contract, without exceptions.
3. Add a [test](tests) that counts calls and drops with several budgets.
4. Update the [API reference](API.md) and the [changelog](CHANGELOG.md).

The code is plain Rattle. No file uses the Rust dialect.

## Worker and width checks

`./run tests/worker_participation.rt` requires permission to start a helper.
Two callbacks must overlap within two seconds. The caller can otherwise
finish both sequentially, which would hide a broken scheduler. Run the
refusal fixtures separately to check the supported fallback behavior.

`./run tests/zero_width.rt` checks chunk numbering, contents and empty
inputs. The executable has a ten-second timeout. The Docker path caps
container memory at 1 GiB. A native compiler checkout uses a 128 MiB
data limit for the executable.

## Proof coverage

Of the 74 `pub fn` definitions across the four library crates, 73 have proved
postconditions. `Stop::is_set` has none, because another thread can set the flag at any
moment and contracts see nothing in an atomic. It is proved not to panic.
This count includes functions that the crates expose to each other. Under the stated
preconditions, including those on callbacks and drops, the proofs also rule out bad indices,
integer overflow and panics.

| Part | What is proved |
| --- | --- |
| `for_callers` | Rejects exactly zero callers and caller counts above the budget. Otherwise callers plus the requested helpers equal the budget. The calculation terminates. |
| `map` and `map_range` | [The proofs](proofs/Fresh.antt) pair each borrowed input with its result and translate local positions to absolute range indices. [Tests](tests/direct_maps.rt) check visits, drops, nesting and ranges ending at `usize::MAX`. |
| `map_owned` | [The proof](loops/proofs/Owned.antt) pairs each batch with an equally long output slice and checks that all slots hold the corresponding results before conversion. [Tests](tests/direct_maps.rt) check forwarding and destruction of move-only values. |
| `generate` | The [slot proof](proofs/Fresh.antt) establishes that every slot is full before conversion and that each returned element satisfies its index's callback contract. [Tests](tests/generate.rt) count visits and drops. |
| [Loops](loops/specs/Lib.antt) | There is one result for each item or index, in order, and it is what the callback gave for that one |
| Batches that skip later windows | Each successful result belongs to its job. On failure, `FirstError` gives a successful prefix and the indexed job's error. [Tests](tests/try_join_all_until_error.rt) check completion of the active window and drops of skipped captures. |
| Maps that skip later windows | [`FirstError`](specs/Lib.antt) relates each earlier input to a success and the indexed input to the returned error. The in-place method preserves the original vector on failure. [Tests](tests/try_map_until_error.rt) count calls and drops. |
| Search | [`First`](specs/Lib.antt) relates the answer to every preceding predicate result and the decisive result, or all results when no such item exists. The ordered pass fills any missing prefix votes, so the proof works even for arbitrary cutoff reads. The comparison and minimum laws cover the cutoff arithmetic. Atomic visibility, scheduling and termination remain outside the proof. [Runtime tests](tests/search.rt) count calls per index and check skipping within a window. |
| `filter_owned` | The mask pairs each item with its predicate result. The output contains the true entries in order, with exactly the counted length, bounded by the input length. Counting and compaction terminate. [Tests](tests/filter_owned.rt) check calls and drops. |
| `filter_map` | Each input has a corresponding optional result satisfying the callback contract. The count used to request output storage equals the length of the ordered sequence of `Some` values and is bounded by the number of decisions. The result is exactly that sequence. Counting and compaction terminate. [Tests](tests/filter_map.rt) count calls and drops. |
| `filter_map_compact` | The ordered decision sequence pairs one optional result with each input. The output contains exactly the retained values and its length cannot exceed the input length. [Tests](tests/filter_map_compact.rt) count calls and drops per index. Scheduler progress remains conditional. |
| `compact` | [The proof](proofs/Compact.antt) joins partition results in order, bounds the exact match count by the input length and checks all slots before conversion. The private loops terminate. The scheduled call depends on worker progress. [Tests](tests/compact.rt) check ordering, calls and drops with move-only values. |
| `zip_map` | Each output belongs to the pair at its index. A mismatch reports both lengths and requires no accepted callback inputs. |
| `map_reduce` | The result combines all the mapped items in their order, in groups of neighbors |
| [Chunks](specs/Lib.antt) | The parts are the whole slice in order. Each answer, and each changed part, belongs to its own part |
| `weighted_chunks` | The sum, the number of ranges, that they cover every row once, and the rule for each cut |
| Jobs | Each result is from its own closure, also through a scope's handle |
| Errors | The result is the first error in order, and everything before it succeeded. `try_map_in_place` leaves the vector as it was |
| [The board](crew/specs/Lib.antt) | A caller takes back exactly its own work that no thread took |

For [`join_handles`](examples/join_handles.rt), each result satisfies the
postcondition of the job recorded by the handle at that position, whether
the poll succeeded or the job needed an explicit join. The [tests](tests/join_handles.rt)
reverse the handles, retain pending polls and count calls and drops under
contention. Those counts are runtime checks.

On a pending `try_join`, the returned handle has the same model as the
one consumed. This model is the original answer record at job creation.
The poll decision uses a separate snapshot taken under the lock. An empty
slot returns the handle. A full slot transfers exactly its value, including
a [completed job returning `None`](tests/scope.rt). The worker can publish
after the snapshot, so a pending return says nothing about the live slot
by the time the caller checks again. The two results of `join_with`
satisfy the postconditions of the spawned job and caller closure respectively.
[Runtime tests](tests/join_with.rt) check repeated pending polls, ready
answers, nested joins and call and drop counts.

The scope contract identifies the budget passed to its callback. With a budget of
one, `spawn` runs the closure before sharing the job and establishes its result
postcondition before returning the handle. This also covers jobs whose handles
are immediately dropped. The handle keeps the original answer record as its model
and the mutex starts with the completed answer under the same job key.
[Inline tests](tests/inline_scope.rt) count calls and drops at each return.

Inside a locked job, claiming the closure clears its slot and leaves the answer alone.
Publishing an answer preserves the work slot. Taking an answer clears its slot and leaves the
work alone. The proof uses a snapshot taken under the lock, since another thread can claim the
answer as soon as the lock is released.

Both removals use [the same helper](crew/src/scope.rt). Its [proof](crew/proofs/Lib.antt)
covers any finite sequence of later removals from the same slot with no intervening write.
Every one returns `None` and the slot stays empty. Publishing an answer starts a new
sequence for the answer slot. The first removal in a nonempty sequence gets exactly
the value in the initial work slot or in the snapshot taken at publication. The initial
work slot belongs to the handle model, even when a worker has already claimed the job.
The runner snapshots the job under the lock before removing its closure. If work
is present, normal return supplies the published answer and the postcondition
of that exact closure. Conversely, each publication by this runner requires that
the snapshot held the original job.

The runner moves a private `Claim` with snapshots from both sides of the
work removal into the job when it publishes. The inline path records the
same evidence. The [handoff proof](crew/proofs/Lib.antt) links each
successful poll to this claim and the exact published answer, including
when the callback returns `None`. Taking the answer leaves both records
intact, so another runner can still see evidence of the publication even
with both slots empty. A pending poll preserves both slots and records
under the lock. These snapshots use no runtime storage.

The mutex contract ties lock acquisitions together by the job's key.
It does not give an ordered list of all acquisitions. The proof therefore
does not count all successful claims or publications across threads.

[Concurrent tests](tests/claim_drain.rt) mix abandoned handles, competing joins
and collection after scope exit. Execution and drop counts are runtime checks.
Dropping a deferred job proves nothing about it, so a scope alone
does not account for the jobs whose handles were dropped.

### Jobs that nobody joins

A [group](crew/src/scope.rt) made by `scope.jobs()` keeps its own copy of each
handle. `finish` runs what the scope still has on offer and then waits for every
job in that list. Its contract says that for each accepted job there is an answer
which meets that closure's postcondition, whether its handle was joined, kept or
dropped. It returns the number of jobs.

This rests on a flag that the runner sets under the lock, in the same step that
publishes the answer. The record of a job can hold the flag only together with
that publication, and it stays set after a handle has taken the answer.
`handle.is_finished()` reads it, so `true` carries the same evidence.

The [unattended example](examples/unattended/src/lib.rt) is a separate proved
crate. It takes any list of closures, drops every handle and still gives the
postcondition of every job. It knows nothing else about the closures, so that
result can only come from running them.

What this leaves out:

- It covers the jobs of a group, which share a closure type. The type of a job
  can't be hidden in a list without losing its contract. Use one group for each type.
- A group that is dropped before `finish` gives no account. The scope still waits.
- Contracts don't count calls. That each closure runs once follows from moving it
  out of its slot, and the [tests](tests/jobs.rt) count calls and drops.
- `finish` returns once the jobs have. It is not proved to end.

For `together` with a budget above one, the caller offers exactly one fewer helper
than the budget, even when the system refuses worker starts. The proof counts entries
added under the board lock. At close, the helpers returned to the caller and the
entries left on the board account for every entry present when the lock was acquired.
Workers may have taken entries between those operations. [Refusal tests](tests/refusal/main.rt)
check callback counts and unjoined jobs at runtime.

The board reserves one thread only while below the requested count. A failed start subtracts
one from the current count, down to zero. The proof of `staff` distinguishes the count observed
at success from the count before a failed reservation. The spin checks its last observation
against the requested count, and `wake` counts notifications sent. These counts say nothing
about when another thread runs.

The [discovery contracts](specs/Lifecycle.antt) describe the owner's
table. A successful claim or completion changes one slot from the
required previous state. Discovering a child also requires a claimed
parent. A failed transition preserves the table. Closing checks for
both pending and claimed IDs. These calls terminate. The connection
between a recorded claim and a particular running job is the owner's
responsibility. [Nested tests](tests/task_tree.rt) check that connection
with real handles, including under refused helper starts.

### Dedicated group shutdown

A [dedicated group](src/group.rt) keeps its own scoped handles. A successful
start preserves the full previous handle sequence and appends one handle.
The [registration contract](specs/Registration.antt) ties the appended
handle to the standard library’s promise for the submitted callback, the
group label and the previous handle count as its index. It compares the
capture and arguments at the same borrow ends. The promise describes the
callback’s result if it finishes, for a stop flag with this group's number.

[`Groups`](src/group.rt) is the only way to open a group. It counts up, so the
number of each group is new among its own, whatever the labels. A started worker's
flag carries that number, and neither starting nor shutting down replaces the flag.
The [apart example](examples/apart/src/lib.rt) proves from this that two groups with
one label have different flags. Two `Groups` count separately. What an atomic
holds is invisible to contracts, so that a flag is set only by its own group
follows from the source, where only `shutdown` stores to the private flag, and from the tests.

Refusal and shutdown close the group, clear its handles and report the
previous count.

The [private drain](src/group/member.rt) consumes a prefix of the handle
iterator. It joins the left part, the middle worker and then the right
part. Both parts have at most half the original length. This keeps join
order and uses logarithmic stack space. Each call accounts for its
consumed prefix and leaves the exact remaining suffix in the iterator.

The [proof](proofs/Joining.antt) combines the individual join outcomes.
On return from shutdown, [the contract](specs/Joining.antt) carries the
standard library's `fulfills` assertion for each original handle. It
hides the result models. No result list is allocated at runtime.
The public return value remains the number joined. Shutdown is proved
to terminate when no handles remain. A nonempty group can wait indefinitely
for a worker. Drop calls shutdown without exposing those outcomes in its
own contract.

The [start proof](proofs/Lib.antt) carries the same outcomes through
a builder refusal. It uses the original handles, before shutdown clears
the group. A closed group has no handles left, so refusing another
start accounts for the empty list. The success branch must establish
`Ok` and the callback promise for the appended handle.

[Group tests](tests/group.rt) check separate stop flags for equal labels,
completion before drop and per-worker effects before the enclosing scope
exits. They include odd and even group sizes and repeated shutdown.
[Refusal tests](tests/group_refusal/run.sh)
substitute the builder failure in a temporary source copy after zero or
two real starts. In the two-start case another group with the same label
stays active and starts a further worker after the refusal. Signal
addresses, capture drops and callback effects are runtime observations.

### How the declarations are counted

The four library source trees contain 149 function declarations. Tests and examples are separate.

| Declarations | Count | Guarantee |
| --- | ---: | --- |
| Public definitions | 73 | Explicit result or state postconditions |
| Private helpers with result or state contracts | 67 | Explicit result or state postconditions |
| [`Work::run` declaration](pieces/src/lib.rt) | 1 | Requires a ready slice and specifies its change through `gives` |
| `Work::run` implementation | 1 | Inherits the trait contract and defines `gives` through the callback's postcondition |
| [`serve`](crew/src/lib.rt) | 1 | The worker has no normal return. Its postcondition excludes returning |
| Generated `Drop` declarations | 4 | The generated destructors inherit the trait contract and explicitly rule out panic |
| `WorkerGroup` destructor | 1 | Calls shutdown and rules out panic |
| `Stop::is_set` | 1 | Reads the flag and rules out panic. A contract sees nothing in an atomic |

In total, 142 declarations have an explicit `ensures` clause. This includes the trait declaration
and the nonreturning worker. The other seven are six trait implementations and `Stop::is_set`. The destructor guarantees
cover panic safety. They do not specify scheduling or the number of jobs run.

Planning the work, the board operations under the lock, and the bounded spins before sleep
are also proved to end. In [pieces](pieces/src/lib.rt), splitting a slice into jobs
and allocating output slots terminate. Once every slot is full, `collect_filled`
terminates and moves the outputs into the result in order. The
[direct map test](pieces/tests/main.rt) checks that each owned output survives
collection and drops exactly once when the caller releases the result.

On an empty slice both `threads_pieces::each_chunk` and `threads_pieces::map`
terminate without scheduling work. The final pass over an empty job list
terminates, as does `Job::run` when its part has already been taken. This
last guarantee starts inside the lock. Nonempty scheduling can still wait
for locks, workers and callbacks.

### A borrowed join with a termination contract

The [two-plan example](examples/plans/src/lib.rt) uses the standard
library's [direct join](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/library/std/src/thread.rt).
It borrows two cost slices and a pool for its planning budget. Each
callback runs `weighted_chunks`, which terminates for any input. The
[contract](examples/plans/specs/Lib.antt) keeps each ordered partition
or overflow result tied to its own input.

The termination proof requires the call's lock limit to exceed
`exit_limit 0`. The child callback has to terminate under the standard
library's lower child limit and the caller's callback under its current
limit. Both planners satisfy these obligations without waiting on locks.
This relies on the standard library's thread progress guarantees. It
gives no time bound. Even with a one-slot plan the example asks for a
new thread. Refusal can abort the program. Shared pool calls instead
let the caller take work after a refused helper start.

Run `./run examples/plans/src/main.rt` for the input checks.
`./run prove` includes `//examples/plans:plans`.

### What is not proved

- **That shared jobs return.** Shared jobs use the standard library's
  `thread::scope` and `Deferred`, because your callbacks may borrow. Both are marked `#[partial]`,
  which means that they promise nothing about ending. The same limit applies to
  `KeyedMutex::with` when a job claims work or transfers an answer. Dedicated
  groups use the partial scoped start and join operations. A callback
  that does not return can block shutdown or drop. The standard library
  has [locks with levels and promises](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/library/std/src/sync/promise.rt)
  that are proved to end, but a promise can only be handed to a new thread that borrows nothing.
  The [tests](tests) run calls inside calls, and many callers at once.
- How many threads help, which one does what, and how fast.
- That a scope with multiple threads runs a job which nobody joins, unless a [group](#jobs-that-nobody-joins)
  accounts for it. The [tests](tests/scope.rt) count the others.
- The proofs rely on the toolchain and its standard library, including its threads and locks.
