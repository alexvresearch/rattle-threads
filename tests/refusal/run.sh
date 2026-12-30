#!/bin/sh
# Refuse worker starts in a temporary copy, and compare the answers with
# serial execution. The library in this repository is not changed.
#
# Every start is refused while one worker is already there. So a request
# for one worker gets it, and a request for more keeps that one.
set -eu
cd "$(dirname "$0")/../.."
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir -p "$stage/tests"
cp run toolchain.sh "$stage/"
cp -R tests/refusal "$stage/tests/"
cp tests/task_tree.rt "$stage/tests/"
for crate in crew pieces loops; do
    mkdir "$stage/$crate"
    cp -R "$crate/src" "$stage/$crate/"
done
cp -R src "$stage/"
cd "$stage"
start='        if Builder::new().spawn(|| serve()).is_err() {'
test "$(grep -cxF "$start" crew/src/lib.rt)" -eq 1 || { echo "the worker start has moved" >&2; exit 1; }
awk -v start="$start" '
    $0 == start {
        print "        let refused = count > 1;"
        print "        println!(\"{} at {} of {}\", if refused { \"refused\" } else { \"started\" }, before, count);"
        print "        if refused || Builder::new().spawn(|| serve()).is_err() {"
        next
    }
    { print }
' crew/src/lib.rt > changed
mv changed crew/src/lib.rt
./run tests/refusal/main.rt > actual
cat actual
at_least() { test "$(grep -cx "$2" actual)" -ge "$1" || { echo "expected $1 or more lines: $2" >&2; exit 1; }; }
at_least 1 'refused at 0 of 2'
at_least 1 'refused at 1 of 2'
test "$(grep -c '^started' actual)" -eq 1
grep -qx 'all invoices match serial execution' actual

# Run in a fresh process so the deep tree sees both kinds of refusal.
./run tests/task_tree.rt > actual
at_least 1 'refused at 0 of 2'
at_least 1 'refused at 1 of 2'
test "$(grep -c '^started' actual)" -eq 1
grep -x 'nested trees complete, each node answered and dropped once' actual
