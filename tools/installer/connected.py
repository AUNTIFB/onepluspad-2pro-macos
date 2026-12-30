# SPDX-License-Identifier: BSD-2-Clause-Patent
"""The devices of this board that wait in fastboot on this computer, from what the bootloader says of their partitions. A device
the board does not describe, connected at the same time, is left out: it is not asked for more, and nothing is written to it."""
import re
import subprocess

from layout import ESP_NAME, GIB, LINUX_ROOTFS_NAME, MACOS_NAME, NVRAM_NAME, SECTOR, VARIANTS, align, need, protected


def fastboot(executable, *args):
    """What fastboot prints: getvar on stderr, devices on stdout."""
    try:
        return subprocess.run([executable, *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=30).stdout
    except FileNotFoundError:
        raise ValueError(f'{executable} not found; install fastboot (Debian/Ubuntu package fastboot)') from None


def model(sizes):
    """The model whose super partition, which no layout changes, has the size in SIZES; None for a device of another board."""
    for name, variant in VARIANTS.items():
        first = next(p['first'] for p in protected(name) if p['name'] == 'super')
        if sizes.get('super') == (variant['super_last_lba'] - first + 1) * SECTOR:
            return name
    return None


def devices(executable='fastboot'):
    """{serial: {partition: bytes}} of this board's devices."""
    found = {}
    for serial in re.findall(r'^(\S+)\s+fastboot\b', fastboot(executable, 'devices'), re.M):
        text = fastboot(executable, '-s', serial, 'getvar', 'all')
        sizes = {name: int(size, 16) for name, size in re.findall(r'partition-size:(\S+?): *(0x[0-9A-Fa-f]+)', text)}
        if model(sizes):
            found[serial] = sizes
    return found


def only(executable='fastboot', otherwise='--serial'):
    """(serial, {partition: bytes}) of the one device of this board; a refusal names OTHERWISE, the way to go without this."""
    found = devices(executable)
    products = ' or '.join(v['product'] for v in VARIANTS.values())
    need(found, f'No {products} is connected in fastboot. Start it in fastboot and check with "fastboot devices", or give {otherwise}')
    need(len(found) == 1, f'{len(found)} devices this could be for are connected in fastboot ({", ".join(sorted(found))}): '
         f'disconnect the others or give {otherwise}')
    return next(iter(found.items()))


def disk_sectors(sizes):
    """The sectors of the disk with these partitions, as layout.plan() puts them behind super: userdata alone to the last usable
    sector, or followed by those of an installation, each aligned, and macos to the last usable sector."""
    end = VARIANTS[model(sizes)]['super_last_lba'] + 1 + sizes['userdata'] // SECTOR
    for name in (LINUX_ROOTFS_NAME, 'linux_data', ESP_NAME, NVRAM_NAME, MACOS_NAME):
        if name in sizes:
            end = align(end) + sizes[name] // SECTOR
    return end + 5


def android_gib(sizes):
    """What Android has beside an installed macOS; None without one."""
    return sizes['userdata'] // GIB if MACOS_NAME in sizes else None


def room_gib(name, sectors):
    """What Android and macOS share on a disk of SECTORS of the model NAME: all behind super."""
    return (sectors - 6 - VARIANTS[name]['super_last_lba']) * SECTOR / GIB
