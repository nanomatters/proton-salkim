import os
import shutil
import sys
import unittest
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


class PrefixFixture(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"HOME": str(root), "STEAM_COMPAT_CLIENT_INSTALL_PATH": str(root)},
                                    clear=True))
        modules = {"protonfixes": ModuleType("protonfixes"), "utilities": SimpleNamespace(proton_add_config=dict)}
        with patch.object(sys, "path", [str(ROOT), *sys.path]), patch.dict(sys.modules, modules):
            loader = SourceFileLoader("proton_launcher", str(ROOT / "proton"))
            launcher = module_from_spec(spec_from_loader(loader.name, loader))
            loader.exec_module(launcher)

        self.launcher = launcher
        self.tool = tool = launcher.g_proton = launcher.Proton(str(root / "tool"))
        self.compat = launcher.g_compatdata = launcher.CompatData(str(root))
        with patch.object(launcher, "default_compat_config", return_value=set()):
            self.session = launcher.g_session = launcher.Session()
        self.session.nvidia_wine_dll_dir = None
        self.enterContext(patch.object(os, "sync"))
        # Only the Steam files under test are supplied by this fixture.
        try_copy = launcher.try_copy

        def copy_fixture(src, dst, **kwargs):
            if os.path.isfile(src):
                try_copy(src, dst, **kwargs)

        self.enterContext(patch.object(launcher, "try_copy", copy_fixture))
        for directory in (tool.fonts_dir, tool.wine_fonts_dir):
            Path(directory).mkdir(parents=True)
        Path(tool.wine_inf).touch()

        self.dlls = []
        for folder, arch in (("system32", "x86_64-windows"), ("syswow64", "i386-windows")):
            relative = Path("drive_c/windows", folder, "d3dx9_24.dll")
            source = Path(tool.lib_dir, "wine", arch, relative.name)
            source.parent.mkdir(parents=True)
            source.write_bytes(bytes(0x40) + b"Wine builtin DLL" + arch.encode())
            template = Path(tool.default_pfx_dir) / relative
            template.parent.mkdir(parents=True)
            template.symlink_to(source)
            self.dlls.append((Path(self.compat.prefix_dir) / relative, source))


class PrefixRecreationTests(PrefixFixture):
    def setUp(self):
        super().setUp()
        self.compat.setup_prefix()
        shutil.rmtree(self.compat.prefix_dir)

    def assert_dlls_copied(self):
        for dll, source in self.dlls:
            self.assertFalse(dll.is_symlink(), dll)
            self.assertEqual(dll.read_bytes(), source.read_bytes())

    def test_recreate_with_matching_config(self):
        self.compat.setup_prefix()
        self.assert_dlls_copied()
        with patch.object(self.compat, "update_builtin_libs") as update:
            self.compat.setup_prefix()
            update.assert_not_called()

    def test_retry_after_interrupted_dll_update(self):
        with patch.object(self.compat, "update_builtin_libs", side_effect=InterruptedError), \
             self.assertRaises(InterruptedError):
            self.compat.setup_prefix()
        self.assertTrue(Path(self.compat.creation_sync_guard).is_file())
        self.compat.setup_prefix()
        self.assert_dlls_copied()


class SteamClientPrefixTests(PrefixFixture):
    def setUp(self):
        super().setUp()
        self.host = Path(os.environ["STEAM_COMPAT_CLIENT_INSTALL_PATH"])
        self.client = Path(self.compat.prefix_dir, "drive_c/Program Files (x86)/Steam")
        self.client.mkdir(parents=True)

    def test_native_client_files_survive_repeated_setup(self):
        legacy = self.host / "legacycompat"
        legacy.mkdir()
        (legacy / "SteamService.exe").write_bytes(b"service")
        (legacy / "steamclient.dll").write_bytes(b"host dll")
        packaged = Path(self.tool.path("GameOverlayRenderer64.dll"))
        packaged.write_bytes(b"packaged overlay")
        names = ("steam.exe", "steamclient.dll", packaged.name)
        for name in names:
            (self.client / name).write_bytes(b"Windows client")

        self.session.env["PROTON_NATIVE_STEAM"] = "1"
        for _ in range(2):
            self.compat.setup_prefix()
            for name in names:
                self.assertEqual((self.client / name).read_bytes(), b"Windows client")

        self.session.env["PROTON_NATIVE_STEAM"] = "0"
        self.compat.setup_prefix()
        self.assertEqual((self.client / "steam.exe").read_bytes(), b"service")
        self.assertEqual((self.client / "steamclient.dll").read_bytes(), b"host dll")
        self.assertEqual((self.client / packaged.name).read_bytes(), b"packaged overlay")


if __name__ == "__main__":
    unittest.main()
