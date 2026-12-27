use std::time::Instant;

fn record(sensor: usize) -> Vec<i16> {
    let mut data = Vec::with_capacity(4_194_304);
    let mut state = sensor as u32 + 1;
    for i in 0..4_194_304usize {
        state = state.wrapping_mul(1664525).wrapping_add(1013904223);
        let noise = (state >> 23) as i32 - 256;
        let phase = (i % (128 + 8 * sensor)) as i32;
        let half = 64 + 4 * sensor as i32;
        let wave = (half - 2 * (phase - half).abs()) * 70;
        let impact = if (i + 31 * sensor) % 23791 < 8 { 16000 } else { 0 };
        data.push((wave + noise + impact) as i16);
    }
    data
}

fn analyze(data: &[i16]) -> Vec<(i64, i64, i64, usize)> {
    let mut result = Vec::with_capacity(data.len() / 4096);
    for window in data.chunks(4096) {
        let mut sum = 0i64;
        let mut energy = 0i64;
        let mut peak = 0i64;
        let mut crossings = 0usize;
        let mut negative = window[0] < 0;
        for sample in window {
            let x = *sample as i64;
            sum += x;
            energy += x * x;
            peak = peak.max(x.abs());
            if negative != (x < 0) { crossings += 1; }
            negative = x < 0;
        }
        result.push((sum, energy, peak, crossings));
    }
    result
}

fn main() {
    use std::sync::mpsc::sync_channel;
    let records: Vec<Vec<i16>> = (0..4usize).map(record).collect();
    let (elapsed, reports) = std::thread::scope(|scope| {
        let mut workers = Vec::new();
        for _ in 0..3 {
            let (send, input) = sync_channel::<&[i16]>(1);
            let (output, recv) = sync_channel(1);
            scope.spawn(move || {
                for data in input {
                    output.send(analyze(data)).unwrap();
                }
            });
            workers.push((send, recv));
        }
        let process = || {
            for (sensor, (send, _)) in workers.iter().enumerate() {
                send.send(&records[sensor]).unwrap();
            }
            let last = analyze(&records[3]);
            let mut reports = Vec::with_capacity(4);
            for (_, recv) in &workers {
                reports.push(recv.recv().unwrap());
            }
            reports.push(last);
            reports
        };
        let warm = process();
        let start = Instant::now();
        let reports = process();
        let elapsed = start.elapsed().as_nanos();
        assert!(warm == reports);
        (elapsed, reports)
    });
    println!("{elapsed}");
    for report in reports {
        for (sum, energy, peak, crossings) in report {
            println!("{sum} {energy} {peak} {crossings}");
        }
    }
}
