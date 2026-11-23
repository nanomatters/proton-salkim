import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import default_pfx


class DefaultPrefixRegistryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.prefix = Path(temp.name)
        self.contents = (
            '[Software\\\\Wine\\\\Fonts\\\\External Fonts] 1\n'
            '"Build font"="Z:\\\\build\\\\font.ttf"\n'
            '"Bundled font"="font.ttf"\n'
            '[Software\\\\Other] 2\n'
            '"Path"="C:\\\\keep"\n'
        )
        for hive in ('system.reg', 'user.reg'):
            (self.prefix / hive).write_text(self.contents)

    def prepare(self):
        with patch.object(default_pfx.subprocess, 'run'):
            default_pfx.make_default_pfx(str(self.prefix), str(self.prefix), False)

    def test_service_hives(self):
        services = ('userlocalsystem.reg', 'userlocalservice.reg', 'usernetworkservice.reg')
        for hive in services:
            (self.prefix / hive).write_text(self.contents)
        self.prepare()
        expected = self.contents.replace('"Build font"="Z:\\\\build\\\\font.ttf"\n', '')
        for hive in (*services, 'system.reg', 'user.reg'):
            self.assertEqual((self.prefix / hive).read_text(), expected, hive)

    def test_only_service_hives_are_optional(self):
        self.prepare()
        self.assertEqual({f.name for f in self.prefix.iterdir()}, {'user.reg', 'system.reg'})
        (self.prefix / 'system.reg').unlink()
        with self.assertRaises(FileNotFoundError):
            self.prepare()
