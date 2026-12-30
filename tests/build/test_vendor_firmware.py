#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""The stock files of the board in $BOARD_DIR are the ones its pins list: each has the pinned bytes, and the board's own directory
has no file that is not pinned or that firmware/vendor/sm8750 has already."""
import hashlib
from pathlib import Path
import runpy
import tomllib
import unittest

BOARD = runpy.run_path(str(Path(__file__).resolve().parents[2] / 'tools/board.py'))


class VendorFirmware(unittest.TestCase):
    def setUp(self):
        self.pins = {prefix + file['path']: file for lock, prefix in (('vendor-firmware', ''), ('sensors', 'sensors/'))
                     for file in tomllib.loads((BOARD['PINS'] / f'{lock}.lock.toml').read_text())['file']}

    def test_each_file_has_the_pinned_bytes(self):
        for name, pin in self.pins.items():
            data = BOARD['firmware'](name).read_bytes()
            self.assertEqual((len(data), hashlib.sha256(data).hexdigest()), (pin['size'], pin['sha256']), name)

    def test_the_board_brings_only_what_is_its_own(self):
        for path in BOARD['FIRMWARE'].rglob('*'):
            if path.is_file() and path.suffix != '.license' and path.name != '.gitattributes':
                name = path.relative_to(BOARD['FIRMWARE']).as_posix()
                self.assertIn(name, self.pins)
                shared = BOARD['CHIP_FIRMWARE'] / name
                self.assertFalse(shared.is_file() and shared.read_bytes() == path.read_bytes(), f'{name} is in {shared.parent}')


if __name__ == '__main__':
    unittest.main()
