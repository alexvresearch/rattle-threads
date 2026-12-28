# Roadmap

The references are `std::thread::scope` and Rayon.

## Available today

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

`find_index`, `any` and `all` skip windows after a decisive result.
The [search example](examples/search.rt) finds the first high sample.

`Pool::filter_map` makes a decision per item on the shared pool and collects
the matches in order on the caller.

`Pool::for_callers` plans shared helper capacity for a known number of callers.
It does not enforce a process limit.

`Pool::fill_by_index` writes directly into an initialized output slice. Use it when
you can reuse storage for the results of an indexed loop.

`Pool::zip_map` pairs two borrowed slices by index. If their lengths differ,
it reports both lengths without mapping a prefix.

## Next

1. Use it in [Rattle Parallel](https://github.com/alexvresearch/rattle-parallel) and [Rattle Tensor](https://github.com/alexvresearch/rattle-tensor), which have their own workers so far.
2. Extend direct writes to loops that return a new vector. Joining their parts still costs time for large, cheap loops.
3. Skip work inside a search window and add separate early-error calls.
4. Jobs that start more jobs in the same scope.
5. Compact matches in parallel with per-part counts and checked output offsets.
6. Sorting. Until then, Rattle Parallel has it.
