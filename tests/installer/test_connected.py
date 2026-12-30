#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""What the installer and tools/build take from the devices connected in fastboot: which one is this board's, how large its disk
is and what Android has beside macOS."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'tools/installer'))
import connected  # noqa: E402
import main  # noqa: E402
from layout import (CFG, DEFAULT_MODEL, DISK_PRESETS, GIB, LAYOUTS, VARIANTS, Partition, Table, plan,  # noqa: E402
                    protected)

FASTBOOT = '''#!/usr/bin/env python3
import json, sys
devices, args = json.load(open(__file__ + '.json')), sys.argv[1:]
if args == ['devices']:
    print(''.join(f'{serial}\\tfastboot\\n' for serial in devices), end='')
elif args[0] == '-s' and args[2:] == ['getvar', 'all']:
    print(devices[args[1]], file=sys.stderr)
else:
    sys.exit(f'fastboot {args}: not a question')
'''
# super of the OnePlus 13, a device that no variant of this board has.
OTHER_SUPER = 15354134528


def table(sectors, model=DEFAULT_MODEL):
    parts = [Partition(p['number'], p['first'], p['last'], p['name'], p['type'], '') for p in protected(model)]
    return Table(sectors, sectors - 6, '', [*parts, Partition(15, parts[-1].last + 1, sectors - 6, 'userdata',
                                                              '1B81E7E6-F50D-419B-A739-2AEEF8DA3335', '')])


def variables(sizes):
    """What the bootloader prints for `getvar all`."""
    return '\n'.join(['(bootloader) current-slot:a', '(bootloader) max-download-size: 0x20000000',
                      *(f'(bootloader) partition-size:{name}: {size:#x}' for name, size in sizes.items()),
                      '(bootloader) unlocked:yes', 'all: ', 'Finished. Total time: 0.012s'])


def sizes(of):
    return {p.name: p.size for p in of.parts}


class ConnectedTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.fastboot = self.root / 'fastboot'
        self.fastboot.write_text(FASTBOOT)
        self.fastboot.chmod(0o755)

    def connect(self, **devices):
        (self.root / 'fastboot.json').write_text(json.dumps({serial: variables(found) for serial, found in devices.items()}))

    def test_the_board_s_device_beside_another(self):
        ours = sizes(table(DISK_PRESETS[512]))
        self.connect(PHONE={**ours, 'super': OTHER_SUPER}, TABLET=ours)
        serial, found = connected.only(self.fastboot)
        self.assertEqual((serial, connected.disk_sectors(found)), ('TABLET', DISK_PRESETS[512]))
        self.assertIsNone(connected.android_gib(found))

    def test_none_or_two_of_the_board_need_the_option(self):
        ours = sizes(table(DISK_PRESETS[512]))
        self.connect(PHONE={**ours, 'super': OTHER_SUPER})
        with self.assertRaisesRegex(ValueError, 'No OnePlus Pad 2 Pro .*is connected in fastboot.* or give --disk-sectors'):
            connected.only(self.fastboot, otherwise='--disk-sectors')
        self.connect(ONE=ours, TWO=ours)
        with self.assertRaisesRegex(ValueError, r'2 devices .*\(ONE, TWO\).* give --serial'):
            connected.only(self.fastboot)
        with self.assertRaisesRegex(ValueError, 'install fastboot'):
            connected.only(self.root / 'missing')

    def test_the_disk_is_the_same_with_and_without_an_installation(self):
        for model in VARIANTS:
            for sectors in DISK_PRESETS.values():
                stock = table(sectors, model)
                self.assertEqual(connected.disk_sectors(sizes(stock)), sectors)
                for layout in LAYOUTS:
                    for android in (CFG['android_gib'], CFG['android_gib'] + 21):
                        with self.subTest(model=model, sectors=sectors, layout=layout, android=android):
                            installed = sizes(plan(stock, layout, 0, android_gib=android))
                            self.assertEqual(connected.model(installed), model)
                            self.assertEqual(connected.disk_sectors(installed), sectors)
                            self.assertEqual(connected.android_gib(installed), android)

    def test_what_android_and_macos_share(self):
        stock = sizes(table(DISK_PRESETS[512]))
        self.assertEqual(connected.room_gib(DEFAULT_MODEL, connected.disk_sectors(stock)), stock['userdata'] / GIB)

    def test_what_the_command_line_leaves_out(self):
        ours = sizes(table(DISK_PRESETS[512]))
        self.connect(PHONE={**ours, 'super': OTHER_SUPER}, TABLET=ours)
        bundle, work = self.root / 'bundle', self.root / 'work'
        for directory in (bundle, work):
            directory.mkdir()
        (bundle / 'install.json').write_text(json.dumps(dict(layout='android-linux-macos', android_gib=48, linux_gib=100)))
        given = []

        def installer(args):
            given.append(args)
            raise StopIteration
        base = ['--fastboot', str(self.fastboot), '--bundle', str(bundle), '--work', str(work)]
        with patch.object(main, 'Installer', installer):
            for argv, expected in (([], ('TABLET', 'android-linux-macos', 48, 100)),
                                   (['install', '--android-gib', '64'], ('TABLET', 'android-linux-macos', 64, 100)),
                                   (['install', '--layout', 'macos'], ('TABLET', 'macos', None, None)),
                                   (['update', '--serial', 'OTHER'], ('OTHER', 'android-linux-macos', None, None))):
                with self.subTest(argv=argv), self.assertRaises(StopIteration):
                    main.cli([*argv, *base])
                self.assertEqual((given[-1].serial, given[-1].layout, given[-1].android_gib, given[-1].linux_gib), expected)
            # Its device waits in the installation environment, or restarted: only the state names it.
            self.connect()
            (work / 'install-state.json').write_text('{"serial": "INTERRUPTED"}')
            with self.assertRaises(StopIteration):
                main.cli(['resume', *base])
            self.assertEqual(given[-1].serial, 'INTERRUPTED')
            for argv, reason in ((base, 'is connected in fastboot'), (['resume', *base[:-1], str(bundle)], 'no interrupted installation'),
                                 (['--bundle', str(work)], 'no install.json there')):
                with self.subTest(reason=reason), contextlib.redirect_stderr(io.StringIO()) as log, self.assertRaises(SystemExit):
                    main.cli(argv)
                self.assertIn(reason, log.getvalue())


if __name__ == '__main__':
    unittest.main()
