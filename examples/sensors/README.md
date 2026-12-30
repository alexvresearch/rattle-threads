# Sensor alerts in sample order

Run this example from the root of rattle-threads on main. Supply four local
source directories in the order shown. The script stages the sources in a
temporary directory and uses Tensor's compiler setup. Have its Docker image
cached locally or set `RATTLE_SOURCE` to a bootstrapped compiler on x86-64
Linux. The script doesn't fetch the libraries or check their revisions.

```sh
./examples/sensors/run.sh \
    "../rattle-tensor" "../rattle-linear-algebra" \
    "../rattle-compression" "../rattle-sparse-matrices"
```

The [program](main.rt) generates 18,000 four-channel samples and recovers
them from a Snappy framed stream. It stores the nonzero readings by row,
scores each row with gains `[1, -2, 0.5, 4]` and checks that converting to
column storage and back preserves the scores. Tensor computes the same scores
in two dense batches. A transposed view checks the sparse entries for channel 2.

For each thread budget, `Pool::filter_map` keeps scores of at least 80 in
sample order. If you only need the first alert, use `Pool::find_index`.
The example checks that both ways agree, even if the threshold leaves no
alerts.

The first line counts bytes, nonzero readings and nonzero readings in
channel 2. Each alert gives the thread budget, zero-based sample index and
score. Expect 74 alerts for each budget of 1, 2 and 4. Output starts with

```text
channels|72000|4237|704
alert|1|89|108.0
```

## Tested sources

Use Tensor's pinned Linear Algebra revision. The example was run with the
following sources and the runner's ordinary `--unproved` build.

| Library | Commit |
| --- | --- |
| rattle-threads (library code) | `647ebfccd0b0a2a0fa0a60ec60a3acbdb7a6cbc9` |
| rattle-tensor | `a795616df2a7789cbccded7f80ccca9d372e7484` |
| rattle-linear-algebra | `0667bb891d44a280c71ae41c54eb0dd2bc57a916` |
| rattle-compression | `181b7d53403b8426c7e0cde1fa558bb6ba01cf8f` |
| rattle-sparse-matrices | `eda40c0186e29e773501a2697cac8080cf48c568` |

The same pipeline also ran with rattle-threads
`e19e5038734347375aa51fb73088b30997527d5b` and input generated outside
the program.

## Replay the pinned consumer

For a repeatable comparison, use Python 3.9 or newer, Git and tar. Run these
commands from the Threads repository root. Each local clone must contain the
objects for its revision. The [replay script](pinned.py) archives the four
peer commits above and Threads `226343fa1be90d6f5e88427fd4affb766a2d8cab`,
which includes the example and runner with the same library sources as
`647ebfc`. Local edits and current branch tips are ignored.

```sh
set -- ../rattle-tensor ../rattle-linear-algebra ../rattle-compression ../rattle-sparse-matrices
python3 -B examples/sensors/test_pinned.py
python3 -B examples/sensors/pinned.py --check "$@"
```

The check verifies Tensor's Linear Algebra revision, compiler image, crate
files and dependency order. It prints the five revisions, image digest and
archived build flags to stderr without fetching libraries or starting Docker
or Bazel. With that image cached, run the example on a Linux x86-64 Docker
target with AVX2.

```sh
unset RATTLE_SOURCE
python3 -B examples/sensors/pinned.py "$@" >docker-alerts.txt 2>docker-build.log
```

The probe records the Docker engine architecture and checks every visible
CPU in the Linux x86-64 guest. Only Docker can proceed with a warning when
a translated guest exposes ARM `asimd` features instead of x86 flags.
Even if a guest reports AVX2, record the physical host architecture
separately. Translation can expose those flags too.

For the second run, use native x86-64 Linux with AVX2 and follow the
[source compiler setup](../../docs/install.md#use-a-compiler-that-you-built).
Use the SHA-256 saved at bootstrap. Keep tracked upstream files clean,
put `bazel` on PATH and cache its dependencies before an offline build.
If you switch hosts, copy the Docker results and set the four paths again.

```sh
export RATTLE_SOURCE=/path/to/upstream
digest=$(cut -d ' ' -f 1 /path/to/rattle-bootstrap.sha256)
python3 -B examples/sensors/pinned.py --check --compiler-sha256 "$digest" "$@"
python3 -B examples/sensors/pinned.py --compiler-sha256 "$digest" "$@" >source-alerts.txt 2>source-build.log
cmp docker-alerts.txt source-alerts.txt
```

With `--compiler-sha256`, the offline check also verifies the upstream Git
revision, location and tracked files, the x86-64 ELF header and the executable
digest. The run repeats those checks and requires AVX2 on every visible CPU.
Without the option, a source run records the digest without comparing it.

Both builds use `--unproved`. Each replay checks the counts and every score,
sample index and budget against an integer reference before printing output.
Keep both logs with the output files. Each successful run records the flags,
compiler digest, target and SHA-256 of all 223 output lines. The expected
output SHA-256 is
`cbf73a32668ea8ce6c83f9d83215f575f501353fa144298d908e4661b2dab3a2`.
