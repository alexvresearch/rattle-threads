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
IMAGE = "ghcr.io/rattle-tools/rattle@sha256:63a26ab8cb51849f2247d9e47f4b2af3a6fcb786e558e908f761bcdba9cdddc8"
LINEAR_CRATES = "matrices pivots rotations spectra singular"


def git(repo, *args, **kwargs):
    # Partial clones must not silently fetch missing commits or blobs.
    env = dict(os.environ, GIT_ALLOW_PROTOCOL="", GIT_NO_LAZY_FETCH="1",
               GIT_NO_REPLACE_OBJECTS="1", GIT_OPTIONAL_LOCKS="0")
    # An inherited Git worktree can override -C for all five repositories.
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY"):
        env.pop(key, None)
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


def tensor_crates(manifest):
    # links() emits the Linear Algebra crates first, then this list in order.
    _, _, rest = manifest.partition("crates='")
    entries, end, _ = rest.partition("'")
    if not end or not entries:
        raise ValueError("Missing Tensor crate list")
    names = []
    available = set(LINEAR_CRATES.split())
    for entry in entries.splitlines():
        name, _, uses = entry.partition(" ")
        if not name.isidentifier() or name in available:
            raise ValueError(f"Invalid or duplicate Tensor crate {name!r}")
        for dep in uses.split(",") if uses else ():
            if dep not in available:
                raise ValueError(f"Tensor crate {name} has unresolved dependency {dep!r}")
        names.append(name)
        available.add(name)
    return names


def resolve(root):
    config = (root / "tensor/toolchain.sh").read_text().splitlines()
    # Only the top-level assignments in this pinned script are settings.
    linear = [line for line in config if line.startswith("linear_algebra=")]
    if linear != ["linear_algebra=" + PINS["linear"]]:
        raise ValueError("Tensor's Linear Algebra pin differs")
    if [line for line in config if line.startswith("image=")] != ["image=" + IMAGE]:
        raise ValueError(f"Expected Tensor's pinned compiler image {IMAGE}")
    # Verify the crate inputs the archived consumer actually passes to Rattle.
    for lib in ("threads", "tensor", "compression", "sparse"):
        if not (root / lib / "src/lib.rt").is_file():
            raise ValueError(f"Missing {lib} root crate")
    for lib, crates in (
        ("threads", "crew pieces loops"),
        ("compression", "compression_lz4 compression_zstd compression_codecs compression_pages"),
        ("linear", LINEAR_CRATES),
    ):
        for crate in crates.split():
            if not (root / lib / crate / "src/lib.rt").is_file():
                raise ValueError(f"Missing {lib}/{crate} crate")
    for name in tensor_crates((root / "tensor/crates.sh").read_text()):
        if not (root / "tensor" / name / "src/lib.rt").is_file():
            raise ValueError(f"Missing Tensor crate {name}")
    return IMAGE


def build_flags(runner):
    # The archived script sets these arguments before appending crate links.
    lines = runner.read_text().replace("\\\n", " ").splitlines()
    matches = [line.strip() for line in lines if line.strip().startswith("set -- build ")]
    if len(matches) != 1:
        raise ValueError("Cannot identify the pinned sensor build flags")
    return " ".join(matches[0].removeprefix("set -- ").split())


def check_target(target, cpuinfo, *, docker=False):
    if target != "Linux x86_64":
        raise ValueError(f"Expected Linux x86_64, got {target}")
    cpus = []
    for line in cpuinfo.splitlines():
        field, _, value = line.partition(":")
        field = field.strip()
        if field == "processor":
            cpus.append({})
        elif field in ("flags", "Features"):
            if not cpus:
                cpus.append({})
            if field in cpus[-1]:
                raise ValueError(f"Duplicate {field} in CPU record")
            cpus[-1][field] = value.split()
    if cpus and all("avx2" in cpu.get("flags", ()) for cpu in cpus):
        return "AVX2 reported"
    if docker and cpus and all("flags" not in cpu and "asimd" in cpu.get("Features", ()) for cpu in cpus):
        return "Translated x86-64 guest exposes ARM features. AVX2 unverified."
    raise ValueError("Expected AVX2 in the flags of every visible CPU")


def check_compiler(compiler, expected_sha256):
    if not compiler.is_file() or not os.access(compiler, os.X_OK):
        raise ValueError("RATTLE_SOURCE must contain an executable build/rattle")
    digest = hashlib.sha256()
    with compiler.open("rb") as stream:
        header = stream.read(64)
        digest.update(header)
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    actual = digest.hexdigest()
    if expected_sha256 is not None and actual != expected_sha256:
        raise ValueError(f"Unexpected compiler SHA-256 {actual}. Check the bootstrap record.")
    # ELF64, little endian, ET_EXEC or ET_DYN, EM_X86_64.
    if (len(header) != 64 or not header.startswith(b"\x7fELF\x02\x01\x01") or
            header[16:18] not in (b"\x02\x00", b"\x03\x00") or header[18:20] != b"\x3e\x00"):
        raise ValueError("Expected an x86-64 ELF compiler at build/rattle")
    return actual


def check_source(path, expected_sha256=None):
    root = path.resolve()
    if (root / "rattle/compiler").is_dir():
        root /= "rattle"
    # Git will also find the right HEAD from any other nested directory.
    revision = git(root, "rev-parse", "--show-prefix", "HEAD", stdout=subprocess.PIPE, text=True)
    if revision.stdout.splitlines() != ["rattle/", COMPILER]:
        raise ValueError(f"Expected upstream Rattle {COMPILER} or its rattle/ directory")
    git(root, "diff", "--quiet", "HEAD", "--", ":/")
    digest = check_compiler(root / "build/rattle", expected_sha256)
    status = "matched supplied digest" if expected_sha256 is not None else "no digest supplied"
    print("Source checkout", COMPILER, "compiler sha256", digest, status, file=sys.stderr)
    return root


def preflight(image, expected_sha256=None):
    if os.environ.get("RATTLE_SOURCE"):
        target = subprocess.check_output(["uname", "-sm"], text=True).strip()
        cpuinfo = Path("/proc/cpuinfo").read_text() if target == "Linux x86_64" else ""
        print(target, check_target(target, cpuinfo), file=sys.stderr)
        root = check_source(Path(os.environ["RATTLE_SOURCE"]), expected_sha256)
        if not shutil.which("bazel"):
            raise ValueError("RATTLE_SOURCE needs bazel on PATH")
        # The staged runner changes its working directory before reading this variable.
        os.environ["RATTLE_SOURCE"] = str(root)
    else:
        # Probe the container target, never the Docker client's architecture.
        platform = subprocess.check_output([
            "docker", "image", "inspect", "--format", "{{.Os}}/{{.Architecture}}", image], text=True).strip()
        if platform != "linux/amd64":
            raise ValueError(f"Expected a linux/amd64 compiler image, got {platform}")
        engine = subprocess.check_output([
            "docker", "info", "--format", "{{.OSType}} {{.Architecture}}"], text=True).strip()
        print("Docker engine", engine, file=sys.stderr)
        info = subprocess.check_output([
            "docker", "run", "--rm", "--pull=never", "--platform", "linux/amd64",
            "--network", "none", "--cap-drop", "ALL", image,
            "sh", "-ec", 'uname -sm; sha256sum "$(command -v rattle)"; cat /proc/cpuinfo'], text=True)
        target, compiler, cpuinfo = info.split("\n", 2)
        print(target, check_target(target, cpuinfo, docker=True), file=sys.stderr)
        print("Docker", image, "compiler sha256", compiler.split()[0], file=sys.stderr)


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
    return hashlib.sha256(output.encode("ascii")).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="check inputs without Docker or Bazel")
    parser.add_argument("--compiler-sha256", help="check RATTLE_SOURCE against the saved bootstrap digest")
    parser.set_defaults(threads=Path(__file__).resolve().parents[2])
    for name in list(PINS)[1:]:
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    if args.compiler_sha256 is not None and not os.environ.get("RATTLE_SOURCE"):
        parser.error("--compiler-sha256 requires RATTLE_SOURCE")
    with TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        for name, pin in PINS.items():
            archive(getattr(args, name), pin, root / name)
            print(name, pin, file=sys.stderr)
        image = resolve(root)
        runner = root / "threads/examples/sensors/run.sh"
        print("Build flags rattle", build_flags(runner), file=sys.stderr)
        if args.check:
            if args.compiler_sha256 is not None:
                check_source(Path(os.environ["RATTLE_SOURCE"]), args.compiler_sha256)
            print("Pinned image", image, file=sys.stderr)
            return
        preflight(image, args.compiler_sha256)
        result = subprocess.check_output(
            [runner, root / "tensor", root / "linear", root / "compression", root / "sparse"])
        digest = verify(result.decode("ascii"))
        print("Verified", len(result.splitlines()), "lines, output sha256", digest, file=sys.stderr)
        sys.stdout.buffer.write(result)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
