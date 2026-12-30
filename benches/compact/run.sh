#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
bench=benches/compact
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export COPYFILE_DISABLE=1
python3 "$bench/bench.py" --generate "$tmp"
mkdir -p "$tmp/build/benches"
cp run toolchain.sh "$tmp/build/"
for dir in src crew/src loops/src pieces/src; do
    mkdir -p "$tmp/build/$dir"
    cp -R "$dir/." "$tmp/build/$dir/"
done
for name in base trial; do
    cp "$tmp/$name.rt" "$tmp/build/benches/workload.rt"
    (cd "$tmp/build"; ./run build-workload) > "$tmp/$name"
    chmod +x "$tmp/$name"
done
cp "$bench/bench.py" "$tmp/"
python=python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14
tar -C "$tmp" -cf - base trial bench.py |
    docker run --rm -i --network none --cap-drop ALL --platform linux/amd64 \
        --cpuset-cpus 0-3 -w /src "$python" sh -ec '
            tar --no-same-owner --warning=no-unknown-keyword -xf -
            exec python3 bench.py --measure
        ' > "$tmp/results.csv"
python3 "$bench/bench.py" "$tmp/results.csv" >&2
cat "$tmp/results.csv"
