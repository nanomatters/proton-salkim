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


class PrefixRecreationTests(PrefixFixture):
    def setUp(self):
        super().setUp()
        self.dlls = []
        for folder, arch in (("system32", "x86_64-windows"), ("syswow64", "i386-windows")):
            relative = Path("drive_c/windows", folder, "d3dx9_24.dll")
            source = Path(self.tool.lib_dir, "wine", arch, relative.name)
            source.parent.mkdir(parents=True)
            source.write_bytes(bytes(0x40) + b"Wine builtin DLL" + arch.encode())
            template = Path(self.tool.default_pfx_dir) / relative
            template.parent.mkdir(parents=True)
            template.symlink_to(source)
            self.dlls.append((Path(self.compat.prefix_dir) / relative, source))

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
        for folder in ("system32", "syswow64"):
            Path(self.tool.default_pfx_dir, "drive_c/windows", folder).mkdir(parents=True)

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

    def test_detach_previous_host_cache_without_game_id(self):
        host_cache = self.host / "appcache"
        host_cache.mkdir()
        (host_cache / "host-data").touch()
        cache = self.client / "appcache"
        self.compat.setup_prefix()
        self.assertFalse(cache.is_symlink())

        # A previous Proton recorded this Steam install in config_info.
        cache.symlink_to(host_cache)
        os.environ["STEAM_COMPAT_CLIENT_INSTALL_PATH"] = ""
        Path(self.compat.creation_sync_guard).unlink()
        with patch.object(self.compat, "copy_pfx", side_effect=InterruptedError), self.assertRaises(InterruptedError):
            self.compat.setup_prefix()
        self.assertFalse(os.path.lexists(cache))
        self.compat.setup_prefix()
        self.assertFalse(os.path.lexists(cache))

        self.session.env["PROTON_NATIVE_STEAM"] = "1"
        self.compat.setup_prefix()
        self.assertFalse(cache.is_symlink())
        (cache / "client-data").touch()
        self.compat.setup_prefix()
        self.assertEqual(set(os.listdir(cache)), {"client-data"})
        self.assertEqual(set(os.listdir(host_cache)), {"host-data"})

    def test_game_library_cache_is_local_and_up_to_date(self):
        os.environ["SteamGameId"] = "1234"
        host = self.host / "appcache"
        source = host / "librarycache/1234"
        source.mkdir(parents=True)
        (host / "appinfo.vdf").touch()
        (host / "librarycache/5678").mkdir()
        (source / "art").mkdir()
        (source / "art/logo").write_bytes(b"first logo")
        (source / "old").write_bytes(b"old")
        cache = self.client / "appcache"
        cache.symlink_to(host)
        self.compat.setup_prefix()
        self.assertFalse(cache.is_symlink())
        self.assertEqual(set(os.listdir(cache)), {"librarycache"})
        self.assertEqual(set(os.listdir(cache / "librarycache")), {"1234"})
        copy = cache / "librarycache/1234"
        self.assertEqual((copy / "art/logo").read_bytes(), b"first logo")
        self.assertFalse((copy / "art/logo").samefile(source / "art/logo"))

        with patch.object(shutil, "copy2", wraps=shutil.copy2) as copy_file:
            self.compat.setup_prefix()
            copy_file.assert_not_called()
        (cache / "librarycache/9999").mkdir()
        (source / "art/logo").write_bytes(b"new")
        (source / "old").unlink()
        self.compat.setup_prefix()
        self.assertEqual((copy / "art/logo").read_bytes(), b"new")
        self.assertFalse((copy / "old").exists())
        self.assertTrue((cache / "librarycache/9999").is_dir())
        # SteamSetup removes the cache it finds in the prefix.
        shutil.rmtree(cache)
        self.assertEqual((source / "art/logo").read_bytes(), b"new")
        self.assertTrue((host / "appinfo.vdf").is_file())

    def test_native_client_keeps_its_own_library_cache(self):
        os.environ["SteamGameId"] = "1234"
        self.session.env["PROTON_NATIVE_STEAM"] = "1"
        source = self.host / "appcache/librarycache/1234"
        source.mkdir(parents=True)
        (source / "host").touch()
        dest = self.client / "appcache/librarycache/1234"
        dest.mkdir(parents=True)
        (dest / "client").touch()
        self.compat.setup_prefix()
        self.assertEqual(set(os.listdir(dest)), {"client"})

    def test_runinprefix_detaches_host_cache(self):
        host = self.host / "appcache"
        host.mkdir()
        (host / "sentinel").touch()
        cache = self.client / "appcache"
        cache.symlink_to(host)
        with patch.object(self.launcher.utilities, "is_driver_loaded", return_value=False, create=True), \
             patch.object(self.launcher.desktop_monitor, "setup_primary_monitor"), \
             patch.object(self.launcher, "find_nvidia_wine_dll_dir", return_value=None):
            self.session.init_session(False)
        self.assertFalse(cache.is_symlink())
        self.assertTrue((host / "sentinel").is_file())
        self.assertFalse(Path(self.compat.creation_sync_guard).exists())

    def test_empty_host_path(self):
        os.environ["STEAM_COMPAT_CLIENT_INSTALL_PATH"] = ""
        cache = self.client / "appcache"
        cache.symlink_to("/appcache")
        self.compat.setup_prefix()
        self.assertFalse(os.path.lexists(cache))
        self.compat.setup_prefix()
        self.assertFalse(os.path.lexists(cache))

        cache.symlink_to("/appcache")
        del os.environ["STEAM_COMPAT_CLIENT_INSTALL_PATH"]
        self.session.env["PROTON_NATIVE_STEAM"] = "1"
        self.compat.setup_prefix()
        self.assertTrue(cache.is_dir())
        self.assertFalse(cache.is_symlink())

    def test_user_cache_is_preserved(self):
        cache = self.client / "appcache"
        custom = self.host / "custom-cache"
        custom.mkdir()
        os.environ["SteamGameId"] = "1234"
        source = self.host / "appcache/librarycache/1234"
        source.mkdir(parents=True)
        (source / "art").touch()
        cache.symlink_to(custom)
        for native in ("0", "1"):
            self.session.env["PROTON_NATIVE_STEAM"] = native
            self.compat.setup_prefix()
            self.assertEqual(cache.readlink(), custom)
        self.assertEqual(list(custom.iterdir()), [])
        cache.unlink()
        cache.mkdir()
        (cache / "keep").touch()
        for native in ("1", "0"):
            self.session.env["PROTON_NATIVE_STEAM"] = native
            self.compat.setup_prefix()
            self.assertFalse(cache.is_symlink())
            self.assertTrue((cache / "keep").is_file())

    def test_library_cache_does_not_write_through_links(self):
        os.environ["SteamGameId"] = "1234"
        source = self.host / "appcache/librarycache/1234"
        source.mkdir(parents=True)
        (source / "logo").write_bytes(b"new")
        (source / "source-link").symlink_to(source / "logo")
        library = self.client / "appcache/librarycache"
        library.parent.mkdir()
        other = self.host / "custom"
        other.mkdir()
        (other / "logo").write_bytes(b"keep")

        library.symlink_to(other)
        self.compat.setup_prefix()
        self.assertEqual(library.readlink(), other)
        self.assertFalse((other / "1234").exists())
        library.unlink()
        library.mkdir()
        dest = library / "1234"
        dest.symlink_to(other)
        self.compat.setup_prefix()
        self.assertEqual(dest.readlink(), other)
        dest.unlink()
        dest.mkdir()
        (dest / "logo").symlink_to(other / "logo")
        self.compat.setup_prefix()
        self.assertEqual((other / "logo").read_bytes(), b"keep")
        self.assertEqual((dest / "logo").read_bytes(), b"new")
        self.assertFalse((dest / "logo").is_symlink())
        self.assertFalse(os.path.lexists(dest / "source-link"))


class SteamLaunchTests(PrefixFixture):
    def launch(self, exe, found=None):
        self.session.remote_debug_cmd = None
        self.session.cmdlineappend = ["-silent"]
        with patch.object(sys, "argv", ["proton", "waitforexitandrun", exe, "-login"]), \
             patch.object(shutil, "which", return_value=None), \
             patch.object(self.session, "run_proc", return_value=37) as run:
            self.assertEqual(self.session.run(), 37)
        argv = run.call_args.args[0]
        self.assertEqual(argv[-3:], [found or exe, "-login", "-silent"])
        return argv[:-3]

    def test_native_client_bypasses_steam_helper(self):
        loader = [self.tool.lib_dir + "/wine/x86_64-unix/wine-preloader", self.tool.lib_dir + "/wine/x86_64-unix/wine"]
        for game_id in ("12345678901234567", "311210"):
            for extra in ({}, {"UMU_ID": "steam", "UMU_USE_STEAM": "1"}):
                with self.subTest(game_id=game_id, extra=extra), \
                     patch.dict(os.environ, {"SteamGameId": game_id, **extra}):
                    self.session.env["PROTON_NATIVE_STEAM"] = "1"
                    self.session.env.pop("WINELOADERNOEXEC", None)
                    self.assertEqual(self.launch(r"C:\Steam\steam.exe"), loader)
                    self.assertEqual(self.session.env["WINELOADERNOEXEC"], "1")
                    self.assertEqual(self.launch("/games/Steam Client/steam.exe"), loader)

    def test_native_client_path_follows_disk_case(self):
        exe = Path(os.environ["HOME"], "Steam Client", "steam.exe")
        exe.parent.mkdir()
        exe.touch()
        self.session.env["PROTON_NATIVE_STEAM"] = "1"
        self.launch(str(exe.parent.parent / "STEAM client" / "Steam.exe"), found=str(exe))
        # With both steam.exe and STEAM.exe present, leave Steam.exe as supplied.
        exe.with_name("STEAM.exe").touch()
        self.launch(str(exe.with_name("Steam.exe")))

    def test_normal_steam_game_keeps_its_helper(self):
        with patch.dict(os.environ, {"SteamGameId": "1234"}):
            self.assertEqual(self.launch("/games/game.exe")[-1], r"c:\windows\system32\steam.exe")


class SteamOverlayTests(PrefixFixture):
    def setUp(self):
        super().setUp()
        self.session.env.update(WAYLAND_DISPLAY="wayland-test", PROTON_ENABLE_WAYLAND="1", SteamGameId="1234",
                                LD_PRELOAD="/steam/gameoverlayrenderer.so:/other.so /steam32/gameoverlayrenderer.so",
                                ENABLE_VK_LAYER_VALVE_steam_overlay_1="1")
        self.enterContext(patch.object(self.launcher.utilities, "is_driver_loaded", return_value=False, create=True))
        self.enterContext(patch.object(self.launcher.desktop_monitor, "setup_primary_monitor"))
        self.enterContext(patch.object(self.launcher, "find_nvidia_wine_dll_dir", return_value=None))
        self.bridge = self.enterContext(patch.object(self.session, "setup_wayland_steam_overlay"))

    def test_native_client_filters_only_host_layers(self):
        Path(self.tool.user_settings_file).touch()
        settings = SimpleNamespace(user_settings={"PROTON_NATIVE_STEAM": "1"})
        self.session.env["VK_LOADER_LAYERS_DISABLE"] = "CUSTOM,VK_LAYER_VALVE_steam_overlay_32"
        with patch.dict(sys.modules, {"user_settings": settings}):
            self.session.init_session(False)
        self.bridge.assert_not_called()
        env = self.session.env
        self.assertEqual(env["PROTON_WAYLAND_STEAM_OVERLAY"], "0")
        self.assertEqual(env["PROTON_DISABLE_LSTEAMCLIENT"], "1")
        self.assertNotIn("steam.exe", self.session.dlloverrides)
        self.assertNotIn("DISABLE_VK_LAYER_VALVE_steam_overlay_1", env)
        self.assertEqual(env["VK_LOADER_LAYERS_DISABLE"].split(","),
                         ["CUSTOM", "VK_LAYER_VALVE_steam_overlay_32", "VK_LAYER_VALVE_steam_overlay_64"])
        self.assertEqual(env["LD_PRELOAD"], "/other.so")
        self.assertEqual(env["ENABLE_VK_LAYER_VALVE_steam_overlay_1"], "1")

    def test_explicit_overlay_opt_out(self):
        self.session.env.update(PROTON_NATIVE_STEAM="1", PROTON_WAYLAND_STEAM_OVERLAY="0")
        self.session.init_session(False)
        self.bridge.assert_not_called()
        self.assertEqual(self.session.env["DISABLE_VK_LAYER_VALVE_steam_overlay_1"], "1")
        self.assertEqual(self.session.env["LD_PRELOAD"], "/other.so")

    def test_native_client_keeps_valve_opt_out(self):
        self.session.env.update(PROTON_NATIVE_STEAM="1", DISABLE_VK_LAYER_VALVE_steam_overlay_1="1")
        self.session.init_session(False)
        self.bridge.assert_not_called()
        self.assertEqual(self.session.env["DISABLE_VK_LAYER_VALVE_steam_overlay_1"], "1")

    def test_linux_steam_game_keeps_overlay(self):
        self.session.init_session(False)
        self.bridge.assert_called_once_with()
        self.assertNotIn("VK_LOADER_LAYERS_DISABLE", self.session.env)
        self.assertNotIn("DISABLE_VK_LAYER_VALVE_steam_overlay_1", self.session.env)


if __name__ == "__main__":
    unittest.main()
