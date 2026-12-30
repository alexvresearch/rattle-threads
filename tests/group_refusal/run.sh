#!/bin/sh
# Substitute the documented builder failure in a temporary copy. Earlier
# workers use real scoped starts. A refused callback is dropped without running.
set -eu
cd "$(dirname "$0")/../.."
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir -p "$stage/tests"
cp run toolchain.sh "$stage/"
cp -R tests/group_refusal "$stage/tests/"
for crate in crew pieces loops; do
    mkdir "$stage/$crate"
    cp -R "$crate/src" "$stage/$crate/"
done
cp -R src "$stage/"
cd "$stage"
start='        let started = Builder::new().spawn_scoped(self.scope, callback);'
test "$(grep -cxF "$start" src/group.rt)" -eq 1 || { echo "group start has moved" >&2; exit 1; }
awk -v start="$start" '
    $0 == start {
        print "        let started = if self.name == \"zero\" || index == 2 {"
        print "            drop(callback);"
        print "            Err(std::io::Error::from_raw_os_error(11))"
        print "        } else {"
        print "            Builder::new().spawn_scoped(self.scope, callback)"
        print "        };"
        next
    }
    { print }
' src/group.rt > changed
mv changed src/group.rt
./run tests/group_refusal/main.rt
