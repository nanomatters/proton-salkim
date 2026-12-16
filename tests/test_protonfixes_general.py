"""Check the Protonfixes patch stack against isolated launcher and prefix fixtures."""
import os
import shutil
import subprocess
import sys
import tarfile
import threading
import unittest
import zipfile
from contextlib import chdir
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "protonfixes"


@unittest.skipUnless((SOURCE / "util.py").exists(), "Protonfixes submodule is unavailable")
class GeneralFixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = Path(cls.enterClassContext(TemporaryDirectory()))
        tree = temp / "protonfixes"
        shutil.copytree(SOURCE, tree, symlinks=True,
                        ignore=shutil.ignore_patterns(".git", "__pycache__", "subprojects"))
        for diff in sorted((ROOT / "patches/protonfixes").rglob("*.patch")):
            subprocess.run(["patch", "--batch", "--silent", "--fuzz=0", "-Np1", "-i", diff],
                           cwd=tree, check=True)

        database = tree / "umu-database.csv"
        database.unlink()
        database.write_text("short,row\nTest game,egs,Example,umu-12345\n")
        cls.enterClassContext(patch.dict(os.environ, {"HOME": str(temp)}, clear=True))
        cls.enterClassContext(patch.object(sys, "path", [str(temp)] + sys.path))
        cls.enterClassContext(patch.dict(sys.modules))
        for name in list(sys.modules):
            if name == "protonfixes" or name.startswith("protonfixes."):
                del sys.modules[name]
        sys.modules["protonfixes.logger"] = SimpleNamespace(log=Mock(), LogLevel=Mock())
        cls.pf = import_module("protonfixes")
        cls.util = cls.pf.util
        cls.fix = cls.pf.fix

    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(chdir(self.home))
        self.enterContext(patch.dict(os.environ, HOME=str(self.home), STEAM_COMPAT_DATA_PATH=str(self.home)))
        self.enterContext(patch.object(sys, "argv", ["proton", "waitforexitandrun", "game.exe"]))
        self.fix.get_game_id.cache_clear()
        self.fix.get_game_name.cache_clear()
        self.util.protonprefix.cache_clear()
        self.prefix = self.util.protonprefix()
        self.prefix.mkdir()

    def test_umu_drive_mappings(self):
        os.environ["UMU_ID"] = "umu-12345"
        drives = self.prefix / "dosdevices"
        drives.mkdir()
        (drives / "u:").symlink_to("/offline/disk")
        (drives / "v:").symlink_to("../drive_c")
        (drives / "w:").mkdir()
        setup = Mock()
        with patch("os.access", return_value=True), patch.object(self.pf.utilities, "_is_directory_empty", return_value=False):
            self.pf.setup_mount_drives(setup)
        setup.assert_called_once_with("gamedrive", "x:", str(self.home))

    def test_xrandr_output_selection(self):
        os.environ["DISPLAY"] = ":0"
        with patch("shutil.which", return_value="xrandr"), patch("subprocess.check_output") as query:
            query.return_value = b"DP-1 connected primary (normal)\ngamescope connected 1602x720+0+0\n"
            self.assertEqual(self.util.get_resolution(), (1602, 720))
            query.return_value += b"DP-2 connected primary 2560x1440-2560+0\n"
            self.assertEqual(self.util.get_resolution(), (2560, 1440))
            query.return_value = b"DP-1 connected primary (normal)\nDP-2 disconnected\n"
            self.assertIsNone(self.util.get_resolution())
            query.side_effect = subprocess.CalledProcessError(1, ["xrandr"])
            self.assertIsNone(self.util.get_resolution())

    def test_home_path_round_trip(self):
        cfg = self.home / "config.ini"
        cfg.write_text('[path]\ncache_dir = "~/disk with spaces/cache"\n')
        settings = self.pf.config.Config(cfg)
        self.assertEqual(settings.path.cache_dir, self.home / "disk with spaces/cache")
        self.assertTrue(settings.write_config_file(cfg))
        self.assertIn("cache_dir = ~/disk with spaces/cache", cfg.read_text())

    def test_default_archive_destinations_follow_working_directory(self):
        cache = self.home / "cache"
        cache.mkdir()
        (cache / "file").write_bytes(b"fixture")
        with tarfile.open(cache / "files.tar.gz", "w:gz") as archive:
            archive.add(cache / "file", arcname="example.txt")
        with zipfile.ZipFile(cache / "other.zip", "w") as archive:
            archive.writestr("other.txt", "OK")
        with patch.object(self.util.config.path, "cache_dir", cache), chdir(self.prefix):
            self.util.install_all_from_tgz("files.tar.gz")
            self.util.install_from_zip("other.zip", "other.txt")
        self.assertEqual((self.prefix / "example.txt").read_bytes(), b"fixture")
        self.assertEqual((self.prefix / "other.txt").read_text(), "OK")

    def test_epic_launcher_registry_key(self):
        os.environ.update(UMU_ID="umu-test", STORE="egs")
        hive = self.prefix / "system.reg"
        with patch.object(self.util, "regedit_add") as add, patch.object(self.util, "protontricks"):
            hive.write_text(r"[Software\\Classes\\com.epicgames.launcher.extra] 123")
            self.assertTrue(self.fix._run_fix("umu-test", "main", default=True))
            add.assert_called_once_with(r"HKCR\com.epicgames.launcher")
            add.reset_mock()
            hive.write_text(r"[Software\\Classes\\COM.EpicGames.Launcher] 456")
            self.assertTrue(self.fix._run_fix("umu-test", "main", default=True))
            add.assert_not_called()

    def test_store_codename_precedes_inferred_prefix_number(self):
        os.environ.update(STORE="EGS", CODENAME="Example", STEAM_COMPAT_DATA_PATH="/disk2/game3")
        self.assertEqual(self.fix.get_game_id(), "umu-12345")
        self.assertEqual(self.fix.get_game_name(), "Test game")
        with patch.dict(os.environ, SteamAppId="850"):
            self.assertEqual(self.fix.get_game_id.__wrapped__(), "850")
        with patch.dict(os.environ, UMU_ID="umu-other"):
            self.assertEqual(self.fix.get_game_id.__wrapped__(), "umu-other")
        with patch.dict(os.environ, CODENAME="unknown", STEAM_COMPAT_DATA_PATH="/prefix"):
            self.assertIsNone(self.fix.get_game_id.__wrapped__())

    def test_only_numeric_umu_ids_supply_missing_compatibility_ids(self):
        with patch.object(self.fix, "_run_fix_local", return_value=True), patch.object(self.fix, "run_checks"):
            for game_id in ("umu-example", "umu-12-extra", "other-12", "umu-0", "123", None):
                self.fix.run_fix(game_id, stage="early")
                self.assertNotIn("STEAM_COMPAT_APP_ID", os.environ)
            os.environ["STEAM_COMPAT_APP_ID"] = "0"
            self.fix.run_fix("umu-123", stage="early")
            self.assertEqual(os.environ["STEAM_COMPAT_APP_ID"], "123")
            self.fix.run_fix("umu-456", stage="early")
            self.assertEqual(os.environ["STEAM_COMPAT_APP_ID"], "123")

    def test_fast_launch_never_opens_dialog(self):
        dialog = self.pf.ZenityWaitDialog("zenity")
        with patch.object(dialog, "_start_one") as start:
            dialog.start(text="Installing")
            dialog.stop()
            start.assert_not_called()
            self.assertFalse(dialog._thread.is_alive())

    def test_stop_during_dialog_creation(self):
        dialog = self.pf.ZenityWaitDialog("zenity")
        dialog.SHOW_DELAY = dialog.MIN_SHOWN = 0
        started = threading.Event()
        child = Mock()
        child.poll.return_value = None

        def create(*args):
            started.set()
            dialog._stop_evt.wait(2)
            return child

        with patch.object(dialog, "_start_one", side_effect=create) as spawn:
            dialog.start(text="Installing")
            self.assertTrue(started.wait(2))
            dialog.stop()
            spawn.assert_called_once()
            child.communicate.assert_called_once_with(b"100\n", timeout=1.0)

    def test_multiple_libraries_and_moved_saves(self):
        os.environ["STEAM_BASE_FOLDER"] = str(self.home)
        (self.home / "steamapps").mkdir()
        first, second = self.home / "empty", self.home / "library 2"
        (self.home / "steamapps/libraryfolders.vdf").write_text(
            '\ufeff"LibraryFolders" { // legacy and new entries\n'
            f'"0" "{first}" "1" {{ "Path" "{second}" }} }}')
        subdir = Path("steamapps/compatdata/582010/pfx/drive_c")
        (first / subdir).mkdir(parents=True)
        save = "Program Files (x86)/Steam/userdata/111/582010"
        source = second / subdir / save
        source.mkdir(parents=True)
        dest = self.prefix / "drive_c" / save
        dest.parent.mkdir(parents=True)
        missing = self.home / "old location"
        dest.symlink_to(missing)
        self.assertTrue(self.util.import_saves_folder(582010, "../../" + save))
        self.assertFalse(missing.is_symlink())
        self.assertEqual(dest.resolve(), source)
        missing.mkdir()
        dest.unlink()
        dest.symlink_to(missing)
        self.assertFalse(self.util.import_saves_folder(582010, "../../" + save))
        self.assertEqual(dest.resolve(), missing)

    def test_account_selection_and_ambiguous_data(self):
        os.environ["STEAM_COMPAT_CLIENT_INSTALL_PATH"] = str(self.home)
        (self.home / "config").mkdir()
        users = self.home / "config/loginusers.vdf"
        users.write_text('"users" { "76561198000000001" { "AccountName" "A" "AutoLogin" "1" } '
                         '"76561198000000002" { "AccountName" "B" "MostRecent" "1" } }')
        self.assertEqual(self.util.get_steam_account_id(), "76561198000000002")
        with patch.dict(os.environ, SteamUser="a"):
            self.assertEqual(self.util.get_steam_account_id(), "76561198000000001")
        with patch.dict(os.environ, SteamUser="missing"):
            self.assertIsNone(self.util.get_steam_account_id())
        users.write_text('"users" { "76561198000000001" {} "76561198000000002" {} }')
        self.assertIsNone(self.util.get_steam_account_id())
        users.write_text('"users" { "76561198000000001" { "AccountName" "A')
        self.assertIsNone(self.util.get_steam_account_id())


if __name__ == "__main__":
    unittest.main()
