# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Version, attribution and release address of the product (tools/board.py), shared by the builders and the installer."""
from datetime import datetime, timezone
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tomllib

ROOT = Path(__file__).resolve().parents[1]
_board = runpy.run_path(str(ROOT / 'tools/board.py'))
BOARD, VERSION, DRIVERS = (_board[name] for name in ('CONFIG', 'VERSION', 'DRIVERS'))
NAME = BOARD['project']['name']
PRODUCT = BOARD['adt']['product']['string']['product-name']
# The UniXNU/DarwinBoot revision of boot/darwin/DarwinBoot (see NOTICE); it names the loader in the firmware identity.
DARWINBOOT = '8544957e04bdc43e2aac9243764ac16979f15c42'
URL = 'https://github.com/yzddmr6/' + NAME
RELEASES = URL + '/releases/download'
# README of the installed identity directory, in both documentation languages.
README = {
    'README': f"""{BOARD['project']['product_zh']} 原生 macOS
项目：{URL} ，作者：yzddmr6。

本目录的 VERSION 记录项目版本、提交号和 UTC 构建日期；NOTICE、LICENSE、LICENSES 和 components 是项目与各组件的声明和许可。

本目录和项目的应用、工具都在启动载荷 BOOT.BIN 的只读项目映像里，随升级一起更换，Data 卷里你的数据不动。本目录的版本不能代替对当前载入内核的检查：在终端运行 `ioreg -p IODeviceTree -n chosen -r -l` 看 system-firmware-version，或运行 `uname -v`。

升级：从项目地址取得新版本，按其中 docs/INSTALL.md 的“升级”一节运行 tools/install update。
""",
    'README.en': f"""Native macOS on the {PRODUCT}
Project: {URL} ; author: yzddmr6.

Here, VERSION records the project version, commit and UTC build date. NOTICE, LICENSE, LICENSES and components hold the notices and licenses of the project and its components.

This directory and the project's apps and tools live in the read-only project image inside the boot payload BOOT.BIN and are replaced by upgrades; your data on the Data volume is left alone. This directory's version does not replace checking the loaded kernel: run `ioreg -p IODeviceTree -n chosen -r -l` in Terminal for system-firmware-version, or `uname -v`.

To upgrade, get the new release from the project URL and run tools/install update as the Upgrade section of its docs/INSTALL.en.md describes.
""",
}


def repository():
    if VERSION is None:
        raise ValueError(f'No VERSION above {_board["DIR"]}: the repository a board is in names the version of what is built for it')
    return VERSION.parent


def version():
    return (repository() / 'VERSION').read_text().strip()


def archived(repo):
    """The commit of a repository's source archive, which git archive writes into .commit; None in a checkout."""
    file = repo / '.commit'
    commit = file.read_text().split()[-1] if file.is_file() else '$'
    return None if commit.startswith('$') else commit[:12]


def revision():
    # The builder passes the revision into its containers, which cannot read a worktree's git directory.
    if os.environ.get('PROJECT_REVISION'):
        return os.environ['PROJECT_REVISION']
    return archived(repository()) or subprocess.check_output(
        ['git', '-C', repository(), 'rev-parse', '--short=12', 'HEAD'], text=True).strip()


def firmware():
    uefi = tomllib.loads((ROOT / 'pins/firmware.lock.toml').read_text())
    loader = f"DarwinBoot {DARWINBOOT[:12]} / UEFI {uefi['tree'][0]['commit'][:12]}"
    values = {'system-firmware-version': f'{NAME} {version()} ({revision()})',
              'firmware-version': loader}
    if any(len(v.encode()) >= 128 for v in values.values()):
        raise ValueError('Firmware identity exceeds the XNU 128-byte buffer')
    return values


def bundle(info, descriptor):
    # An explicit empty string denotes an original project component.
    authors = descriptor['copyright']
    if not isinstance(authors, str):
        raise ValueError('Bundle copyright must be a string')
    info['CFBundleVersion'] = info['CFBundleShortVersionString'] = version()
    prefix = f'{authors}; ' if authors else ''
    info['NSHumanReadableCopyright'] = prefix + 'Copyright © 2026 yzddmr6 · github.com/yzddmr6/' + NAME
    return info


def kext_entries(entries, descriptors):
    for entry in entries:
        identifier = entry.get('CFBundleIdentifier')
        if identifier in descriptors:
            bundle(entry, descriptors[identifier])
            if 'OSBundleCompatibleVersion' in entry:
                entry['OSBundleCompatibleVersion'] = version()
        for dependency in entry.get('OSBundleLibraries', {}):
            if dependency in descriptors:
                entry['OSBundleLibraries'][dependency] = version()


def _notices(repo, target):
    target.mkdir(exist_ok=True)
    for name in ('NOTICE', 'LICENSE'):
        shutil.copyfile(repo / name, target / name)
    for source in (repo / 'LICENSES').glob('*.txt'):
        (target / 'LICENSES').mkdir(exist_ok=True)
        shutil.copyfile(source, target / 'LICENSES' / source.name)


def stage(directory):
    # directory holds only the identity: start empty, so a file removed from the repository leaves the image too.
    shutil.rmtree(directory, ignore_errors=True)
    target = directory / 'Library/Application Support' / NAME
    target.mkdir(parents=True, exist_ok=True)
    date = datetime.fromtimestamp(int(os.environ['SOURCE_DATE_EPOCH']), timezone.utc) if 'SOURCE_DATE_EPOCH' in os.environ else datetime.now(timezone.utc)
    (target / 'VERSION').write_text(f'{version()}\ncommit={revision()}\nbuilt={date.date().isoformat()}\n')
    _notices(repository(), target)
    if repository() != ROOT:
        _notices(ROOT, target / 'components')
    # Preserve the full component notices and original license texts as well.
    for repo, drivers in dict.fromkeys([(ROOT, ROOT / 'drivers'), (repository(), DRIVERS)]):
        for source in sorted(drivers.rglob('*')):
            if source.is_file() and source.name in ('LICENSE', 'NOTICE', 'NOTICE.md'):
                dest = target / 'components' / source.relative_to(repo)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, dest)
    for name, text in README.items():
        (target / name).write_text(text)
    return target
