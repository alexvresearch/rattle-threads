#!/bin/sh
# Compile this example against the caller's local checkouts. Builds run offline.
set -eu
if [ "$#" != 4 ]; then
    echo "Usage: $0 /path/to/rattle-tensor /path/to/rattle-linear-algebra /path/to/rattle-compression /path/to/rattle-sparse-matrices" >&2
    exit 2
fi
unset CDPATH
peer=$(cd "$1" && pwd -P)
linear=$(cd "$2" && pwd -P)
compression=$(cd "$3" && pwd -P)
sparse=$(cd "$4" && pwd -P)
cd "$(dirname "$0")/../.."
. "$peer/toolchain.sh"
. "$peer/crates.sh"
if [ -z "${RATTLE_SOURCE-}" ]; then
    docker image inspect "$image" >/dev/null
fi
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir -p "$stage/peer" "$stage/sparse" "$stage/compression"
cp -R "$sparse/src" "$stage/sparse/"
cp -R "$compression/src" "$stage/compression/"
for name in compression_lz4 compression_zstd compression_codecs compression_pages; do
    mkdir "$stage/compression/$name"
    cp -R "$compression/$name/src" "$stage/compression/$name/"
done
cp -R src "$stage/"
for name in crew pieces loops; do
    mkdir "$stage/$name"
    cp -R "$name/src" "$stage/$name/"
done
cp "examples/sensors/main.rt" "$stage/app.rt"
for name in crates.sh src $names; do
    if [ -d "$peer/$name/src" ]; then
        mkdir "$stage/peer/$name"
        cp -R "$peer/$name/src" "$stage/peer/$name/src"
    else
        cp -R "$peer/$name" "$stage/peer/"
    fi
done
for name in matrices pivots rotations spectra singular; do
    mkdir -p "$stage/peer/linear-algebra/$name"
    cp -R "$linear/$name/src" "$stage/peer/linear-algebra/$name/"
done
COPYFILE_DISABLE=1 tar -cf - -C "$stage" src crew pieces loops peer compression sparse app.rt |
    with_rattle sh -ec '
        tar --no-same-owner --warning=no-unknown-keyword -xf -
        set -- build --unproved --table-space 33554432 --crate-name app --output "$PWD/app" \
            --library-crates core,os,access,heap,global,alloc,std
        for dep in core os access heap global alloc std; do
            set -- "$@" "$dep=$RATTLE_HOME/lib/std/$dep/$dep.rti"
        done
        for dep in compression_lz4 compression_zstd compression_codecs; do
            set -- "$@" "$dep=$PWD/compression/$dep/src/lib.rt,core,os,std"
        done
        parts=compression_lz4,compression_zstd,compression_codecs
        rattle "$@" \
            "compression_pages=$PWD/compression/compression_pages/src/lib.rt,core,os,std,$parts" \
            "compression=$PWD/compression/src/lib.rt,core,os,std,$parts,compression_pages" \
            "threads_crew=$PWD/crew/src/lib.rt,core,os,std" \
            "threads_pieces=$PWD/pieces/src/lib.rt,core,os,std,threads_crew" \
            "threads_loops=$PWD/loops/src/lib.rt,core,os,std,threads_pieces" \
            "threads=$PWD/src/lib.rt,core,os,std,threads_crew,threads_pieces,threads_loops" \
            "sparse=$PWD/sparse/src/lib.rt,core,os,std" \
            $(cd peer && . ./crates.sh && links) \
            "app=$PWD/app.rt,core,os,std,compression,sparse,tensor,threads"
        exec timeout -k 3s 90s "$PWD/app"
    '
