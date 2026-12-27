"""Compare every vibration window with the Rust scoped-worker result."""

from pathlib import Path
import re
import subprocess


def describe():
    return {
        "peer": "Rust std::thread::scope",
        "version": "rustc 1.100.1",
        "options": "--edition=2024 -O, three reusable workers plus caller",
        "sensors": 4,
        "samples_per_sensor": 4_194_304,
        "window_samples": 4096,
    }


def setup():
    pass


def parse(lines):
    if len(lines) != 4096:
        raise ValueError(f"Expected 4096 windows, received {len(lines)}")
    rows = []
    for i, line in enumerate(lines):
        if not re.fullmatch(r"-?[0-9]+ [0-9]+ [0-9]+ [0-9]+", line):
            raise ValueError(f"Invalid window {i}")
        rows.append(tuple(map(int, line.split())))
    return rows


def peer():
    run = subprocess.run([Path(__file__).resolve().parents[1] / ".work/bench/peer"], check=True, stdout=subprocess.PIPE, text=True, timeout=120)
    timer, *lines = run.stdout.splitlines()
    if not re.fullmatch(r"[1-9][0-9]*", timer):
        raise ValueError("Invalid Rust elapsed time")
    return int(timer), parse(lines)


def check(lines, expected):
    rows = parse(lines)
    for i, (row, reference) in enumerate(zip(rows, expected, strict=True)):
        if row != reference:
            raise ValueError(f"Sensor {i // 1024}, window {i % 1024}: {row} != {reference}")
    return {"windows": len(rows), "exact_integers": 4 * len(rows)}
