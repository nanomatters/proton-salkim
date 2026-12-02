"""Exercise Sarek's incremental source preparation without a cross compiler."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(os.environ.get("PROTON_SOURCE", Path(__file__).resolve().parents[1]))
HUD_HEADER = Path("src/dxvk/hud/dxvk_hud_process.h")


class SarekBuildTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.src = root / "checkout"
        self.obj = root / "build"
        self.obj.mkdir()
        self.sarek = self.src / "extras/dxvk-sarek"
        (self.sarek / HUD_HEADER.parent).mkdir(parents=True)
        (self.sarek / "sample.cpp").write_text("upstream\n")
        (self.sarek / "version.h.in").write_text("@VCS_TAG@\n")
        self.header = self.src / "dxvk" / HUD_HEADER
        self.header.parent.mkdir(parents=True)
        self.header.write_text("shared header\n")
        self.patch = self.src / "patches/extras/dxvk-sarek/0001.patch"
        self.patch.parent.mkdir(parents=True)
        self.write_patch("patched")
        for args in (["init", "-q"], ["add", "."],
                     ["-c", "user.name=Test", "-c", "user.email=test@example.org",
                      "-c", "commit.gpgsign=false", "commit", "-qm", "Fixture"]):
            subprocess.run(["git", *args], cwd=self.src, check=True, timeout=30)
        (self.obj / "Makefile").write_text(f"""
SHELL := /bin/bash
SRCDIR := {self.src}
SRC := $(abspath $(SRCDIR))
OBJ := $(CURDIR)
DST_LIBDIR := $(OBJ)/dist/lib
i386_SOURCE_DATE_EPOCH := 2
x86_64_SOURCE_DATE_EPOCH := 2
arm64ec_SOURCE_DATE_EPOCH := 2
include {ROOT}/make/utility.mk
include {ROOT}/make/rules-source.mk
$(eval $(call rules-source,patches,$(SRC)/patches))
include {ROOT}/extras/build-dxvk-sarek.mk
built: $(OBJ)/.dxvk-sarek-source | $(OBJ)/.dxvk-sarek-post-source
	touch $@
""")
        self.staged = self.obj / "src-dxvk-sarek"
        self.built = self.obj / "built"

    def write_patch(self, replacement):
        self.patch.write_text(f"--- a/sample.cpp\n+++ b/sample.cpp\n@@ -1 +1 @@\n-upstream\n+{replacement}\n")

    def build(self):
        result = subprocess.run(["make", "-j4", "built"], cwd=self.obj, capture_output=True,
                                text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_unchanged_build_and_shared_header_edit(self):
        self.build()
        source = self.staged / "sample.cpp"
        header = self.staged / HUD_HEADER
        paths = (source, header, self.built)
        mtimes = [path.stat().st_mtime_ns for path in paths]
        self.assertEqual(source.read_text(), "patched\n")
        self.build()
        self.assertEqual([path.stat().st_mtime_ns for path in paths], mtimes)

        self.header.write_text("new header\n")
        self.build()
        self.assertEqual(header.read_bytes(), self.header.read_bytes())
        self.assertEqual(source.stat().st_mtime_ns, mtimes[0])
        self.assertGreater(self.built.stat().st_mtime_ns, mtimes[2])

    def test_patch_edit_removal_and_upstream_change(self):
        self.build()
        source = self.staged / "sample.cpp"
        self.write_patch("new patch")
        self.build()
        self.assertEqual(source.read_text(), "new patch\n")
        patched_build = self.built.stat().st_mtime_ns
        self.patch.unlink()
        self.patch.parent.rmdir()
        self.build()
        self.assertEqual(source.read_text(), "upstream\n")
        self.assertGreater(source.stat().st_mtime_ns, patched_build)

        (self.sarek / "sample.cpp").write_text("new upstream\n")
        self.build()
        self.assertEqual(source.read_text(), "new upstream\n")


if __name__ == "__main__":
    unittest.main()
