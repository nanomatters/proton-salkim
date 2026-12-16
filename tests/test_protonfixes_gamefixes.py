"""Exercise the packaged game fixes without running Wine or installing redistributables."""
import os
import shutil
import struct
import subprocess
import sys
import unittest
from contextlib import chdir
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "protonfixes"
PATCHES = ROOT / "patches/protonfixes/0003-gamefixes"


@unittest.skipUnless((SOURCE / "util.py").exists(), "Protonfixes submodule is unavailable")
class GameFixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tree = Path(cls.enterClassContext(TemporaryDirectory()))
        for folder in ("gamefixes-steam", "gamefixes-umu"):
            shutil.copytree(SOURCE / folder, tree / folder, symlinks=True)
        for name in ("util.py", "fix.py"):
            shutil.copyfile(SOURCE / name, tree / name)
        for diff in sorted(PATCHES.glob("*.patch")):
            subprocess.run(["patch", "--batch", "--silent", "--fuzz=0", "-Np1", "-i", diff],
                           cwd=tree, check=True)

        # Load the dispatcher and utilities without starting the launcher at import.
        package = ModuleType("protonfixes")
        package.__path__ = [str(tree), str(SOURCE)]
        cls.enterClassContext(patch.dict(sys.modules, {
            "protonfixes": package,
            "protonfixes.config": SimpleNamespace(config=Mock()),
            "protonfixes.logger": SimpleNamespace(log=Mock()),
        }))
        cls.fix = import_module("protonfixes.fix")
        cls.util = import_module("protonfixes.util")
        cls.enterClassContext(patch.object(cls.fix, "get_game_name", return_value="Test game"))

    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(chdir(root))
        self.enterContext(patch.dict(os.environ, {"STEAM_COMPAT_DATA_PATH": str(root)}, clear=True))
        self.enterContext(patch.object(sys, "argv", ["proton", "waitforexitandrun", "game.exe"]))
        self.util.protonprefix.cache_clear()
        self.prefix = self.util.protonprefix()
        self.prefix.mkdir()
        self.env = {}
        self.session = SimpleNamespace(env=self.env, cmdlineappend=[])
        self.enterContext(patch.object(self.util, "protonmain", SimpleNamespace(g_session=self.session)))
        self.tricks = self.enterContext(patch.object(self.util, "protontricks"))
        self.overrides = self.enterContext(patch.object(self.util, "winedll_override"))

    def launch(self, app, stage="main"):
        self.assertTrue(self.fix._run_fix(app, stage), app)

    def test_wayland_focus_defaults(self):
        for app, verb in (("230410", "hidewineexports=enable"), ("61500", "icodecs")):
            with self.subTest(app=app):
                self.env.clear()
                self.launch(app)
                self.assertNotIn("WAYLANDDRV_FOCUS_LOSS", self.env)
                self.tricks.assert_called_with(verb)
                self.env["WINE_GRAPHICS_DRIVER"] = "wayland"
                self.launch(app)
                self.assertEqual(self.env["WAYLANDDRV_FOCUS_LOSS"], "0")
                self.env["WAYLANDDRV_FOCUS_LOSS"] = "1"
                self.launch(app)
                self.assertEqual(self.env["WAYLANDDRV_FOCUS_LOSS"], "1")

    def test_refresh_default_and_explicit_arguments(self):
        for args in ([], ["-refresh", "90"], ["-Refresh=144"]):
            sys.argv[3:] = args
            self.launch("231430")
            self.launch("231430")
            self.assertEqual(sys.argv[3:], args or ["-refresh", "120"])
            self.tricks.assert_called_with("ucrtbase2019")
        sys.argv[3:] = []
        self.session.cmdlineappend = ["-refresh", "75"]
        self.launch("231430")
        self.assertEqual(sys.argv[3:], [])

    def test_wolfenstein_cache_directories(self):
        root = self.prefix / "drive_c/users/steamuser/AppData/Local/MachineGames"
        for app, name in (("201810", "The New Order"), ("350080", "The Old Blood")):
            self.launch(app)
            self.launch(app)
            self.assertTrue((root / f"Wolfenstein {name}").is_dir())

    def test_shader_compilers_and_umu_alias(self):
        self.launch("306130")
        self.tricks.assert_called_once_with("d3dcompiler_47")
        for app in ("1041720", "umu-1041720"):
            self.tricks.reset_mock()
            self.launch(app)
            self.assertEqual(self.tricks.call_args_list, [call("d3dcompiler_43"), call("d3dcompiler_47")])

    def test_skyrim_se_only_in_shared_bethesda_script(self):
        for app in ("22330", "72850", "377160", "1716740"):
            self.launch(app)
        self.tricks.assert_not_called()
        Path("skse64_loader.exe").touch()
        sys.argv[2] = "SkyrimSELauncher.exe"
        self.launch("489830")
        self.tricks.assert_called_once_with("d3dcompiler_47")
        self.assertEqual(sys.argv[2], "skse64_loader.exe")

    def test_dll_load_order(self):
        self.launch("223710")
        self.launch("2399420")
        self.assertEqual(self.overrides.call_args_list, [
            call("opengl32", self.util.OverrideOrder.NATIVE_BUILTIN),
            call("d3dx11_43", self.util.OverrideOrder.BUILTIN),
        ])

    def test_bioshock_leaves_hidraw_alone(self):
        with patch.object(self.util, "regedit_add") as add:
            for app in ("7670", "8850", "409710", "409720"):
                self.env.clear()
                self.launch(app)
                self.assertEqual(self.env, {"WINEESYNC": "", "WINEFSYNC": ""})
            add.assert_not_called()

    def test_last_winetricks_version_wins(self):
        (self.prefix / "winetricks.log.forced").write_text("win10\nvcrun2022\n")
        log = self.prefix / "winetricks.log"
        log.write_text("win10\nwinxp\ndotnet40\ndotnet48\n")
        self.assertFalse(self.util.checkinstalled("win10"))
        self.assertTrue(self.util.checkinstalled("winxp"))
        self.assertTrue(self.util.checkinstalled("vcrun2022"))
        self.assertTrue(self.util.checkinstalled("dotnet48"))
        log.write_text("winxp\ndotnet48\nwin10\npowershell\n")
        self.assertTrue(self.util.checkinstalled("win10"))
        self.assertFalse(self.util.checkinstalled("winxp"))

    def test_star_citizen_launcher(self):
        self.launch("umu-starcitizen", "early")
        self.assertEqual(os.environ["PROTON_DLL_COPY"], "*")
        system = self.prefix / "drive_c/windows/system32"
        system.mkdir(parents=True)
        (system / "cryptbase.dll").write_bytes(b"existing")
        (system / "devobj.dll").symlink_to("missing.dll")
        with patch.object(self.util, "patch_libcuda") as libcuda:
            self.launch("umu-starcitizen")
            libcuda.assert_not_called()
        self.assertEqual((system / "cryptbase.dll").read_bytes(), b"existing")
        self.assertEqual(os.readlink(system / "devobj.dll"), "missing.dll")
        self.assertEqual(os.readlink(system / "drvstore.dll"), "security.dll")
        self.assertEqual(self.tricks.call_args_list, [
            call("powershell"), call("vcrun2022"), call("dotnet48"), call("win10"),
        ])

    def test_medium_changes_only_stale_audio_ids(self):
        profile = self.prefix / "drive_c/users/steamuser/AppData/Local/Medium/Saved/SaveGames/1/PlayerProfile.sav"
        profile.parent.mkdir(parents=True)
        tag = b"AudioDeviceUID\0\x0e\0\0\0Int64Property\0" + struct.pack("<iiB", 8, 0, 0)
        stale = tag + struct.pack("<q", 42)
        default = tag + struct.pack("<q", -1)
        active = tag + struct.pack("<q", 0x4D60B789)
        registry = self.prefix / "system.reg"
        registry.write_text("WINE REGISTRY Version 2\n")
        profile.write_bytes(stale)
        self.launch("1293160")
        self.assertEqual(profile.read_bytes(), stale)
        registry.write_text(
            r"[Software\\Microsoft\\Windows\\CurrentVersion\\MMDevices\\Audio\\Render\\"
            r"{ABCDEF01-1234-5678-90ab-ABCDEF012345}]" '\n"DeviceState"=dword:00000001\n')
        for data in (active, default, stale[:-2], tag[:-1], stale + stale, stale.replace(b"Int64", b"Float")):
            profile.write_bytes(data)
            self.launch("1293160")
            self.assertEqual(profile.read_bytes(), data)
        profile.write_bytes(b"before" + stale + b"after")
        self.launch("1293160")
        self.assertEqual(profile.read_bytes(), b"before" + default + b"after")

    def test_vrchat_fallback_and_opt_out(self):
        plugins = self.prefix / "drive_c/users/steamuser/AppData/Roaming/yt-dlp/plugins"
        self.launch("438100")
        plugin, = plugins.rglob("vrchat_visionos.py")
        sibling = plugin.with_name("custom.py")
        sibling.touch()

        extract = Mock()

        class YoutubeIE:
            def _real_extract(self, url):
                return extract(self._downloader.params["extractor_args"]["youtube"]["player_client"], url)

        with patch.dict(sys.modules, {
            "yt_dlp.extractor.youtube": SimpleNamespace(YoutubeIE=YoutubeIE),
            "yt_dlp.extractor.youtube._base": SimpleNamespace(INNERTUBE_CLIENTS={"visionos": {}}),
        }):
            exec(compile(plugin.read_bytes(), str(plugin), "exec"), {})

        player = YoutubeIE()
        options = {"player_client": ["original"]}
        player._downloader = SimpleNamespace(params={"extractor_args": {"youtube": options}})
        playable = {"formats": [{"vcodec": "avc1", "acodec": "mp4a"}]}
        extract.return_value = playable
        self.assertIs(player._real_extract("video"), playable)
        extract.assert_called_once_with(["original"], "video")

        extract.side_effect = [
            {"formats": []},
            {"formats": [{"protocol": "m3u8", "manifest_url": "https://test/stream", "acodec": "none"}]},
        ]
        result = player._real_extract("video")
        extract.assert_called_with(["visionos"], "video")
        self.assertEqual(result["formats"][0]["url"], "https://test/stream")
        self.assertEqual(options["player_client"], ["original"])
        extract.side_effect = [ValueError("initial error"), ValueError("second error")]
        with self.assertRaisesRegex(ValueError, "initial error"):
            player._real_extract("video")
        self.assertEqual(options["player_client"], ["original"])

        os.environ["PROTON_VRCHAT_YOUTUBE_FALLBACK"] = "0"
        self.launch("438100")
        self.assertFalse(plugin.exists())
        self.assertTrue(sibling.exists())


if __name__ == "__main__":
    unittest.main()
