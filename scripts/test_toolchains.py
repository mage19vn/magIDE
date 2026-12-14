"""Regression checks for compiler discovery on end-user machines."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from apps.desktop import toolchains


class ToolchainTests(unittest.TestCase):
    def test_compiler_outside_path_and_sibling_debugger(self):
        with tempfile.TemporaryDirectory(prefix="compiler space ") as folder:
            directory = Path(folder)
            suffix = ".exe" if sys.platform == "win32" else ""
            for name in ("g++", "gdb"):
                (directory / (name + suffix)).touch()
            with patch.dict(os.environ, {"PATH": ""}), patch.object(toolchains, "compiler_bins", return_value=iter([directory])), \
                    patch.object(toolchains, 'apple_compiler', return_value='g++'):
                tools = toolchains.resolve_tools({"cpp": "g++", "gdb": "gdb"})
            self.assertEqual(tools["cpp"], str((directory / ("g++" + suffix)).resolve()))
            self.assertEqual(tools["gdb"], str((directory / ("gdb" + suffix)).resolve()))

    def test_real_cpp_run_without_compiler_on_path(self):
        from scripts.test_m1 import Peer
        compiler = toolchains.resolve_tools({})["cpp"]
        name = 'magide-core.exe' if sys.platform == 'win32' else 'magide-core'
        core = Path(os.environ.get('MAGIDE_TEST_CORE', str(Path(__file__).resolve().parents[1] / 'target/debug' / name)))
        if not core.is_file() or not Path(compiler).is_file():
            self.skipTest("Build the core and install g++ for the integration check")
        with patch.dict(os.environ, {"PATH": ""}):
            peer = Peer([str(core)])
        try:
            identifier = peer.request("run", {"language": "cpp", "source": '#include <iostream>\nint main(){ std::cout << "42"; }', "input": "", "tools": {"cpp": compiler}})
            result, events = peer.until(lambda e: e.get("request_id") == identifier and e.get("event") == "finished", seconds=40)
            self.assertEqual(result["result"]["status"], "ok", result)
            output = b"".join(bytes(e["result"]["bytes"]) for e in events if e.get("event") == "output" and e["result"]["stream"] == "stdout")
            self.assertEqual(output, b"42")
        finally:
            peer.close()
            for stream in (peer.process.stdin, peer.process.stdout, peer.process.stderr):
                stream.close()

    def test_explicit_missing_configuration_is_preserved(self):
        with patch.object(toolchains.shutil, "which", return_value=None), patch.object(toolchains, "compiler_bins", return_value=iter([])):
            self.assertEqual(toolchains.resolve_tools({"cpp": "missing-custom-compiler"})["cpp"], "missing-custom-compiler")

    def test_quoted_path_and_empty_setting(self):
        with tempfile.TemporaryDirectory(prefix="compiler space ") as folder:
            compiler = Path(folder) / "custom-g++.exe"
            compiler.touch()
            with patch.object(toolchains.shutil, "which", side_effect=lambda value: str(compiler) if value == str(compiler) else None), patch.object(toolchains, "compiler_bins", return_value=iter([])):
                tools = toolchains.resolve_tools({"cpp": ' "' + str(compiler) + '" ', "gdb": " "})
            self.assertEqual(tools["cpp"], str(compiler.resolve()))
            self.assertEqual(tools["gdb"], "gdb")


if __name__ == "__main__":
    unittest.main()
