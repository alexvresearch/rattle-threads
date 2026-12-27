#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
dir=$(mktemp -d .analysis.XXXXXX)
trap 'rm -f "$dir/check.rt"; rmdir "$dir"' EXIT
# Compile the real scan without the timing harness.
sed -n '/^fn analyze(/,/^}/p' benches/workload.rt > "$dir/check.rt"
cat >> "$dir/check.rt" <<'RT'

fn reference(data: &[i16]) -> Vec<(i64, i64, i64, usize)> {
    let mut rows = Vec::new();
    for samples in data.chunks(4096) {
        let mut sum = 0i64;
        let mut energy = 0i64;
        let mut peak = 0i64;
        let mut changes = 0usize;
        for i in 0..samples.len() {
            let x = samples[i] as i64;
            sum += x;
            energy += x * x;
            peak = peak.max(x.abs());
            if i > 0 && (samples[i - 1] < 0) != (x < 0) {
                changes += 1;
            }
        }
        rows.push((sum, energy, peak, changes));
    }
    rows
}

fn main() {
    let mut data = Vec::new();
    assert!(analyze(&data).is_empty());
    for _ in 0..4096usize { data.push(i16::MIN); }
    assert!(analyze(&data) == reference(&data));
    // The transition from MIN to zero between windows must not count.
    let values = [0i16, -1, 1, i16::MIN, i16::MAX, 0, -23];
    for i in 0..97usize {
        data.push(values[i % values.len()]);
        assert!(analyze(&data) == reference(&data));
        assert!(analyze(&data[4096..]) == reference(&data[4096..]));
    }
    // Every signed 16-bit amplitude, alternating a negative and a nonnegative.
    let mut alternating = Vec::new();
    for i in 0..32768i32 {
        alternating.push(i as i16);
        alternating.push((-1 - i) as i16);
    }
    assert!(analyze(&alternating) == reference(&alternating));
    println!("window analysis ok");
}
RT
./run "$dir/check.rt"
