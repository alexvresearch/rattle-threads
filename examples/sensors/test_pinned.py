"""Run with python3 -B examples/sensors/test_pinned.py. No compiler required."""
import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory

import pinned


class SensorReplay(unittest.TestCase):
    def test_alerts_and_order(self):
        output = pinned.expected()
        self.assertEqual(len(output.splitlines()), 223)
        self.assertTrue(output.startswith("channels|72000|4237|704\nalert|1|89|108.0\n"))
        pinned.verify(output)
        for bad in (output[:-5], output + "extra\n", output.replace("108.0", "107.0", 1),
                    output.replace("alert|2|", "alert|4|", 1)):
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

    def test_wrong_source_host_never_invokes_build_tools(self):
        with patch.dict(pinned.os.environ, RATTLE_SOURCE="checkout"), \
                patch.object(pinned.subprocess, "check_output", return_value="Darwin arm64") as uname, \
                patch.object(pinned.subprocess, "run") as run:
            with self.assertRaisesRegex(ValueError, "Linux x86_64"):
                pinned.preflight("unused")
            uname.assert_called_once_with(["uname", "-sm"], text=True)
            run.assert_not_called()

    def test_mismatched_linear_algebra(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tensor").mkdir()
            (root / "tensor/toolchain.sh").write_text("linear_algebra=HEAD\n")
            with self.assertRaisesRegex(ValueError, "Linear Algebra pin"):
                pinned.resolve(root)

    def test_missing_crate(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tensor").mkdir()
            (root / "tensor/toolchain.sh").write_text("linear_algebra=" + pinned.PINS["linear"])
            with self.assertRaisesRegex(ValueError, "Missing threads root crate"):
                pinned.resolve(root)

    def test_missing_object(self):
        with TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                pinned.archive(Path(tmp), pinned.PINS["tensor"], Path(tmp) / "out")
            self.assertFalse((Path(tmp) / "out").exists())


if __name__ == "__main__":
    unittest.main()
