"""Regression tests for the CI adapters. No compiler, Godot or network required."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.render_diff import check_outputs


class LintTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.bin = self.root / "tools"
        self.bin.mkdir()
        shutil.copy(Path(__file__).with_name("lint.sh"), self.bin)
        (self.bin / "check_rules.py").touch()
        (self.bin / "check_functions.py").touch()
        self.stub("lizard", "exit 0")
        self.stub("ruff", "exit 0")
        self.stub("cmake", "mkdir -p build/tidy; echo '[]' >build/tidy/compile_commands.json")
        self.stub("clang-format-18", 'test "$3" = "native/src/test file.cpp"')
        self.stub("clang-tidy-18", 'test "$4" = "native/src/test file.cpp"')
        for args in (
            ["init", "-q"],
            ["-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qm", "base", "--allow-empty"],
        ):
            subprocess.run(["git", *args], cwd=self.root, check=True)
        src = self.root / "native/src"
        src.mkdir(parents=True)
        (src / "test file.cpp").touch()
        subprocess.run(["git", "add", "native"], cwd=self.root, check=True)

    def stub(self, name, body):
        path = self.bin / name
        path.write_text("#!/bin/sh\n" + body + "\n")
        path.chmod(0o755)

    def lint(self, base="HEAD"):
        env = {**os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}"}
        return subprocess.run(["bash", "tools/lint.sh", base], cwd=self.root, env=env, text=True, capture_output=True)

    def test_paths_with_spaces_and_invalid_base(self):
        result = self.lint()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotEqual(self.lint("missing-ref").returncode, 0)

    def test_stderr_only_failures(self):
        for tool in ("clang-format-18", "clang-tidy-18", "cmake"):
            with self.subTest(tool=tool):
                self.stub(tool, "echo 'process stopped' >&2; exit 42")
                result = self.lint()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("process stopped", result.stdout + result.stderr)
                self.assertNotIn("lint: all clean", result.stdout)
                self.stub(tool, "exit 0")

    def test_missing_database(self):
        self.stub("cmake", "exit 0")
        self.assertNotEqual(self.lint().returncode, 0)


class RenderTests(unittest.TestCase):
    def test_missing_sidecar_view_or_image(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            args = (folder, ["A"], ["game"])
            with self.assertRaises(SystemExit):
                check_outputs(*args)
            meta = folder / "map.json"
            meta.write_text(json.dumps({"name": "A", "views": [{"view": "game", "image": "map.png"}]}))
            with self.assertRaises(SystemExit):
                check_outputs(*args)
            image = folder / "map.png"
            image.touch()
            with self.assertRaises(SystemExit):
                check_outputs(*args)
            image.write_bytes(b"nonempty")
            check_outputs(*args)
            with self.assertRaises(SystemExit):
                check_outputs(folder, ["A"], ["game", "se"])
