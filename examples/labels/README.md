# Number rows inside a window

A table can keep its old row labels outside the current page. The
[caller](src/lib.rt) accepts an initialized slice, a starting offset and
a row count. It splits off the page and uses `Pool::fill_by_index` to
write each row's position within that page.

For example, start with `[81, 82, 83, 84, 85, 86]`. At offset 2 with
count 3, the result is `[81, 82, 0, 1, 2, 86]`. The first callback
index in the selected range is zero even though the first selected row
is two positions into the table. Callbacks can finish in any order.

## Run on main

Use a main checkout with the [usual toolchain](../../docs/install.md).
The v0.1.1 release supports [mapping a range](https://github.com/alexvresearch/rattle-threads/blob/v0.1.1/examples/loops.rt).
It predates `fill_by_index`.

```sh
./run examples/labels/src/main.rt
./run prove
```

The [program](src/main.rt) prints `row numbering passed` after checking
one and four threads. The second command checks the library and the
`//examples/labels:labels` caller. The program itself runs with `--unproved`.

## What the caller checks

- A valid window returns `true`. The labels before and after it stay
  unchanged. Every selected label equals its local index.
- A count of zero succeeds anywhere up to and including the end of the
  slice. Even an empty table accepts offset zero. No label changes.
- An offset past the end or a count larger than the remaining space
  returns `false` and leaves the entire slice unchanged. The caller checks
  the offset first and then subtracts it from the length. Even a count
  of `usize::MAX` cannot overflow this check.

The proof describes the result on return. Like `fill_by_index`, the
caller has no termination guarantee. The [library tests](../../tests/fill_by_index.rt)
separately count callback invocations and drops during reuse.
