"""Check installation and migration of the Intel graphics extensions DLL."""
import ast
import io
import os
from pathlib import Path
import shutil
import stat
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
TREE = ast.parse((ROOT / "proton").read_text())


class IgdextPrefixTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="igdext-prefix-")
        self.addCleanup(self.temporary.cleanup)
        root = Path(self.temporary.name)
        self.prefix = root / "prefix"
        self.prefix.mkdir()
        self.source = root / "package" / "x86_64-windows" / "igdext64.dll"
        self.source.parent.mkdir(parents=True)
        self.legacy = self.prefix / "drive_c/windows/system32/DriverStore/FileRepository/igd_faux.inf_1/igdext64.dll"
        self.current = self.prefix / "drive_c/windows/system32/driverstore/filerepository/igd_faux.inf_1/igdext64.dll"
        klass = next(node for node in TREE.body if isinstance(node, ast.ClassDef) and node.name == "CompatData")
        helpers = [node for node in TREE.body if isinstance(node, ast.FunctionDef)
                   and node.name in ("file_exists", "makedirs", "try_copy")]
        install = next(node for node in klass.body if isinstance(node, ast.FunctionDef) and node.name == "install_igdext")
        self.namespace = {"os": os, "shutil": shutil, "stat": stat, "copyfile": shutil.copyfile,
                          "g_proton": SimpleNamespace(arch_pe_dir=lambda *args: str(self.source.parent) + "/")}
        exec(compile(ast.Module(body=helpers + [install], type_ignores=[]), str(ROOT / "proton"), "exec"),
             self.namespace)

    def install(self):
        tracked = io.StringIO()
        self.namespace["install_igdext"](SimpleNamespace(prefix_dir=str(self.prefix)), tracked)
        return tracked.getvalue().splitlines()

    def test_missing_package_preserves_existing_dll(self):
        self.legacy.parent.mkdir(parents=True)
        self.legacy.write_bytes(b"old DLL")
        self.assertEqual(self.install(), [])
        self.assertEqual(self.legacy.read_bytes(), b"old DLL")
        self.assertFalse(self.current.exists())

    def test_installs_and_tracks_package(self):
        self.source.write_bytes(b"Intel DLL")
        self.assertIn(str(self.current.relative_to(self.prefix)), self.install())
        self.assertEqual(self.current.read_bytes(), b"Intel DLL")

    def test_migrates_case_and_preserves_siblings(self):
        self.source.write_bytes(b"Intel DLL")
        self.legacy.parent.mkdir(parents=True)
        self.legacy.write_bytes(b"old DLL")
        sibling = self.legacy.parent / "other.dll"
        sibling.write_bytes(b"other")
        self.install()
        self.assertFalse(self.legacy.exists())
        self.assertEqual(sibling.read_bytes(), b"other")
        self.assertEqual(self.current.read_bytes(), b"Intel DLL")

    def test_empty_legacy_directories_removed_only_inside_driverstore(self):
        self.source.write_bytes(b"Intel DLL")
        self.legacy.parent.mkdir(parents=True)
        self.legacy.write_bytes(b"old DLL")
        self.install()
        self.assertFalse((self.prefix / "drive_c/windows/system32/DriverStore").exists())
        self.assertTrue(self.current.exists())


if __name__ == "__main__":
    unittest.main()
