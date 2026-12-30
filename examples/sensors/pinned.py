"""Replay the five-library sensor example from local Git objects."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

PINS = {
    "threads": "226343fa1be90d6f5e88427fd4affb766a2d8cab",
    "tensor": "a795616df2a7789cbccded7f80ccca9d372e7484",
    "linear": "0667bb891d44a280c71ae41c54eb0dd2bc57a916",
    "compression": "181b7d53403b8426c7e0cde1fa558bb6ba01cf8f",
    "sparse": "eda40c0186e29e773501a2697cac8080cf48c568",
}
COMPILER = "3237c1496bb7566637d2bacf51c67d8c984d4e56"


def git(repo, *args, **kwargs):
    # Partial clones must not silently fetch missing commits or blobs.
    env = dict(os.environ, GIT_ALLOW_PROTOCOL="", GIT_NO_LAZY_FETCH="1",
               GIT_NO_REPLACE_OBJECTS="1", GIT_OPTIONAL_LOCKS="0")
    return subprocess.run(["git", "-C", repo, *args], env=env, check=True, **kwargs)


def archive(repo, pin, out):
    tar = out.with_suffix(".tar")
    try:
        git(repo, "archive", "--format=tar", "-o", tar, pin, stderr=subprocess.PIPE)
    except subprocess.CalledProcessError as exc:
        raise ValueError(f"Cannot archive {pin} from {repo}. Supply a local clone containing that revision.") from exc
    out.mkdir()
    subprocess.run(["tar", "-xf", tar, "-C", out], check=True)
    tar.unlink()


def resolve(root):
    config = (root / "tensor/toolchain.sh").read_text().splitlines()
    if "linear_algebra=" + PINS["linear"] not in config:
        raise ValueError("Tensor's Linear Algebra pin differs")
    # Verify the crate inputs the archived consumer actually passes to Rattle.
    for lib in ("threads", "tensor", "compression", "sparse"):
        if not (root / lib / "src/lib.rt").is_file():
            raise ValueError(f"Missing {lib} root crate")
    for lib, crates in (
        ("threads", "crew pieces loops"),
        ("compression", "compression_lz4 compression_zstd compression_codecs compression_pages"),
        ("linear", "matrices pivots rotations spectra singular"),
    ):
        for crate in crates.split():
            if not (root / lib / crate / "src/lib.rt").is_file():
                raise ValueError(f"Missing {lib}/{crate} crate")
    manifest = (root / "tensor/crates.sh").read_text().split("crates='", 1)
    if len(manifest) != 2:
        raise ValueError("Missing Tensor crate list")
    for entry in manifest[1].split("'", 1)[0].splitlines():
        name = entry.split()[0]
        if not (root / "tensor" / name / "src/lib.rt").is_file():
            raise ValueError(f"Missing Tensor crate {name}")
    image, = [line[6:] for line in config if line.startswith("image=")]
    return image


def check_target(target, cpuinfo):
    if target != "Linux x86_64":
        raise ValueError(f"Expected Linux x86_64, got {target}")
    flags = [line.split() for line in cpuinfo.splitlines() if line.startswith("flags")]
    if not flags or any("avx2" not in row for row in flags):
        raise ValueError("Expected AVX2 in the flags of every visible CPU")


def preflight(image):
    if os.environ.get("RATTLE_SOURCE"):
        target = subprocess.check_output(["uname", "-sm"], text=True).strip()
        cpuinfo = Path("/proc/cpuinfo").read_text() if target == "Linux x86_64" else ""
        check_target(target, cpuinfo)
        print(target, "AVX2 reported", file=sys.stderr)
        root = Path(os.environ["RATTLE_SOURCE"]).resolve()
        if (root / "rattle/compiler").is_dir():
            root /= "rattle"
        compiler = root / "build/rattle"
        if not compiler.is_file() or not os.access(compiler, os.X_OK):
            raise ValueError("RATTLE_SOURCE must contain an executable build/rattle")
        if git(root, "rev-parse", "HEAD", stdout=subprocess.PIPE).stdout.decode().strip() != COMPILER:
            raise ValueError(f"Expected upstream Rattle {COMPILER}")
        git(root, "diff", "--quiet", "HEAD", "--", ":/")
        if not shutil.which("bazel"):
            raise ValueError("RATTLE_SOURCE needs bazel on PATH")
        digest = hashlib.sha256()
        with compiler.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        print("Source checkout", COMPILER, "compiler sha256", digest.hexdigest(), file=sys.stderr)
        # The staged runner changes its working directory before reading this variable.
        os.environ["RATTLE_SOURCE"] = str(root)
    else:
        # Probe the container target, never the Docker client's architecture.
        subprocess.run(["docker", "image", "inspect", image], stdout=subprocess.DEVNULL, check=True)
        info = subprocess.check_output([
            "docker", "run", "--rm", "--pull=never", "--platform", "linux/amd64",
            "--network", "none", "--cap-drop", "ALL", image,
            "sh", "-ec", "uname -sm; cat /proc/cpuinfo"], text=True)
        target, _, cpuinfo = info.partition("\n")
        if target == "Linux x86_64" and "Features" in cpuinfo and "flags" not in cpuinfo:
            print("Translated x86-64 guest exposes ARM features. AVX2 unverified.", file=sys.stderr)
        else:
            check_target(target, cpuinfo)
            print(target, "AVX2 reported", file=sys.stderr)
        print("Docker", image, file=sys.stderr)


def expected():
    # Score in half units to keep the independent reference integral.
    alerts = []
    nonzero = channel2 = 0
    for i in range(18000):
        a, b, c, d = (i % span if i % period == 0 else 0
                      for period, span in ((7, 16), (17, 8), (23, 10), (89, 31)))
        nonzero += sum(bool(x) for x in (a, b, c, d))
        channel2 += bool(c)
        score = 2 * a - 4 * b + c + 8 * d
        if score >= 160:
            alerts.append((i, score))
    lines = [f"channels|72000|{nonzero}|{channel2}"]
    for budget in (1, 2, 4):
        lines.extend(f"alert|{budget}|{i}|{score / 2:.1f}" for i, score in alerts)
    return "\n".join(lines) + "\n"


def verify(output):
    if output != expected():
        raise ValueError("Sensor counts, scores or alert order differ from the reference")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="resolve sources only, without Docker or Bazel")
    parser.set_defaults(threads=Path(__file__).resolve().parents[2])
    for name in list(PINS)[1:]:
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        for name, pin in PINS.items():
            archive(getattr(args, name), pin, root / name)
            print(name, pin, file=sys.stderr)
        image = resolve(root)
        if args.check:
            print("Pinned image", image, file=sys.stderr)
            return
        preflight(image)
        result = subprocess.check_output(
            [root / "threads/examples/sensors/run.sh", root / "tensor", root / "linear",
             root / "compression", root / "sparse"], text=True)
        verify(result)
        sys.stdout.write(result)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
