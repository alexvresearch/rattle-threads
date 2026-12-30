"""Run with python3 -B examples/sensors/test_pinned.py. No compiler required."""
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pinned


class SensorReplay(unittest.TestCase):
    def test_alerts_and_order(self):
        output = pinned.expected()
        self.assertEqual(len(output.splitlines()), 223)
        self.assertTrue(output.startswith("channels|72000|4237|704\nalert|1|89|108.0\n"))
        self.assertEqual(pinned.verify(output),
                         "cbf73a32668ea8ce6c83f9d83215f575f501353fa144298d908e4661b2dab3a2")
        for bad in (output[:-5], output + "extra\n", output.replace("108.0", "107.0", 1),
                    output.replace("alert|2|", "alert|4|", 1), output.replace("\n", "\r\n")):
            with self.assertRaises(ValueError):
                pinned.verify(bad)

    def test_target(self):
        pinned.check_target("Linux x86_64", "flags : sse avx avx2 fma")
        for platform, flags in (("Darwin arm64", "flags : avx2"),
                                ("Linux aarch64", "flags : avx2"),
                                ("Linux x86_64", "flags : avx avx2extra"),
                                ("Linux x86_64", "flags : avx2\nflags : avx"),
                                ("Linux x86_64", "")):
            with self.assertRaises(ValueError):
                pinned.check_target(platform, flags)

    def test_cpu_with_missing_flags(self):
        first = "processor : 0\nflags : avx2\n\n"
        pinned.check_target("Linux x86_64", first + "processor : 1\nflags : sse avx2")
        for second in ("processor : 1\n", "processor : 1\nflags_extra : avx2",
                       "processor : 1\nflags : avx", "processor : 1\nFeatures : asimd"):
            with self.subTest(cpu=second), self.assertRaisesRegex(ValueError, "AVX2"):
                pinned.check_target("Linux x86_64", first + second)

    def test_wrong_source_host_never_invokes_build_tools(self):
        with patch.dict(pinned.os.environ, RATTLE_SOURCE="checkout"), \
                patch.object(pinned.subprocess, "check_output", return_value="Darwin arm64") as uname, \
                patch.object(pinned.subprocess, "run") as run:
            with self.assertRaisesRegex(ValueError, "Linux x86_64"):
                pinned.preflight("unused")
            uname.assert_called_once_with(["uname", "-sm"], text=True)
            run.assert_not_called()

    def test_only_docker_can_use_the_translated_guest(self):
        arm = "processor : 0\nFeatures : fp asimd aes"
        with self.assertRaisesRegex(ValueError, "AVX2"):
            pinned.check_target("Linux x86_64", arm)
        status = pinned.check_target("Linux x86_64", arm, docker=True)
        self.assertIn("AVX2 unverified", status)
        for info in ("some Features", "processor : 0\nFeatures :", arm + "\nflags : sse"):
            with self.assertRaisesRegex(ValueError, "AVX2"):
                pinned.check_target("Linux x86_64", info, docker=True)

    def test_unrelated_source_checkout(self):
        with patch.dict(pinned.os.environ, GIT_DIR="other.git"), \
                self.assertRaisesRegex(ValueError, "Expected upstream Rattle"):
            pinned.check_source(Path(__file__).resolve().parent)

    def test_digest_cannot_fall_back_to_docker(self):
        result = subprocess.run(
            [sys.executable, "-B", pinned.__file__, "--compiler-sha256", "0" * 64, ".", ".", ".", "."],
            env=dict(os.environ, RATTLE_SOURCE=""), capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("--compiler-sha256 requires RATTLE_SOURCE", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_changed_bootstrap(self):
        script = Path(__file__).with_name("run.sh")
        with self.assertRaisesRegex(ValueError, "compiler SHA-256"):
            pinned.check_compiler(script, "0" * 64)

    def test_wrong_compiler_format(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "rattle"
            # A shell script and an ELF header for AArch64.
            arm = b"\x7fELF\x02\x01\x01" + bytes(9) + b"\x02\x00\xb7\x00" + bytes(44)
            for data in (b"#!/bin/sh\n", arm):
                path.write_bytes(data)
                path.chmod(0o700)
                with self.subTest(data=data), self.assertRaisesRegex(ValueError, "x86-64 ELF"):
                    pinned.check_compiler(path, None)

    def test_mismatched_linear_algebra(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tensor").mkdir()
            for prefix in ("", "linear_algebra=" + pinned.PINS["linear"] + "\n"):
                (root / "tensor/toolchain.sh").write_text(prefix + "linear_algebra=HEAD\n")
                with self.assertRaisesRegex(ValueError, "Linear Algebra pin"):
                    pinned.resolve(root)

    def test_tensor_crate_order(self):
        good = "crates='shapes\ntensors shapes\nsolving tensors,matrices'"
        self.assertEqual(pinned.tensor_crates(good), ["shapes", "tensors", "solving"])
        for bad in ("tensors shapes\nshapes", "tensors bad_pin", "matrices", "a\na", "a\n\nb", "../a"):
            with self.subTest(crates=bad), self.assertRaisesRegex(ValueError, "Tensor"):
                pinned.tensor_crates("crates='" + bad + "'")

    def test_missing_crate(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tensor").mkdir()
            (root / "tensor/toolchain.sh").write_text(
                "linear_algebra=" + pinned.PINS["linear"] + "\nimage=" + pinned.IMAGE)
            with self.assertRaisesRegex(ValueError, "Missing threads root crate"):
                pinned.resolve(root)

    def test_changed_toolchain(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tensor").mkdir()
            config = "linear_algebra=" + pinned.PINS["linear"] + "\n"
            for image in ("", "image=other:latest\n", "image=" + pinned.IMAGE + "\nimage=other:latest\n"):
                (root / "tensor/toolchain.sh").write_text(config + image)
                with self.assertRaisesRegex(ValueError, "image"):
                    pinned.resolve(root)
        with patch.dict(os.environ, RATTLE_SOURCE=""), \
                patch.object(pinned.subprocess, "check_output", return_value="linux/arm64\n") as inspect, \
                patch.object(pinned.subprocess, "run") as run:
            with self.assertRaisesRegex(ValueError, "linux/amd64"):
                pinned.preflight(pinned.IMAGE)
            self.assertEqual(inspect.call_count, 1)
            run.assert_not_called()

    def test_missing_object(self):
        with TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                pinned.archive(Path(tmp), pinned.PINS["tensor"], Path(tmp) / "out")
            self.assertFalse((Path(tmp) / "out").exists())


if __name__ == "__main__":
    unittest.main()
