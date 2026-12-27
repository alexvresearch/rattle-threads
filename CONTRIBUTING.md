# Contributing to Rattle Threads

## Run the checks

Use Docker with Linux x86-64 and AVX2. On Apple silicon it runs under
translation. The [runner](run) pins the Rattle image and streams the source
into it. To use your own build of the compiler instead, set
[`RATTLE_SOURCE`](docs/install.md#use-a-compiler-that-you-built).

| Command | What it checks |
| --- | --- |
| `./run test` | Every call with several budgets, with drops, errors, nested calls and several callers |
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

## Proof coverage

Every public function has a proved contract. The proofs also rule out bad indices, integer
overflow and panics, as long as the callbacks don't panic.

| Part | What is proved |
| --- | --- |
| [Loops](loops/specs/Lib.antt) | There is one result for each item or index, in order, and it is what the callback gave for that one |
| `map_reduce` | The result combines all the mapped items in their order, in groups of neighbors |
| [Chunks](specs/Lib.antt) | The parts are the whole slice in order. Each answer, and each changed part, belongs to its own part |
| `weighted_chunks` | The sum, the number of ranges, that they cover every row once, and the rule for each cut |
| Jobs | Each result is from its own closure, also through a scope's handle |
| Errors | The result is the first error in order, and everything before it succeeded. `try_map_in_place` leaves the vector as it was |
| [The board](crew/specs/Lib.antt) | A caller takes back exactly its own work that no thread took |

The planning and joining around the threads is also proved to end.

### What is not proved

- That a call returns. It waits for its callbacks and for locks, and the standard library
  promises nothing about when those end. The [tests](tests) run calls inside calls, and many callers at once.
- How many threads help, which one does what, and how fast.
- That a scope runs a job which nobody joins. The [tests](tests/scope.rt) count them.
- The proofs rely on the toolchain and its standard library, including its threads and locks.

Nine private functions in `crew` return nothing and only run, wake, wait for or tell other
threads, so no clause says what they give: `linger`, `staff`, `wake`, `serve`, `finish`,
`wait`, `Helper::run`, and `run` and `end` of a job. The job's own invariant checks that `end`
stores a result of the right closure.
