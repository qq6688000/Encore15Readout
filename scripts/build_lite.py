#!/usr/bin/env python3
"""Prepare public dependencies and build the target-version compatibility library."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

import build_local_compat as base

SCRIPTS = Path(__file__).resolve().parent
BUILD = base.ROOT / 'build'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, default=None,
                        help='target dyld shared cache; set ENCORE_TARGET_CACHE for the active baseline')
    parser.add_argument('--target-ios', default=os.environ.get('ENCORE_TARGET_IOS', '16.0'))
    parser.add_argument('--tbds', type=Path, default=None)
    parser.add_argument('--compat-name', default=os.environ.get('ENCORE_COMPAT_NAME', 'EncoreApps16'))
    args = parser.parse_args()
    cache = args.cache or Path(os.environ.get('ENCORE_TARGET_CACHE', str(BUILD / 'ios16-cache/dyld_shared_cache_arm64')))
    tbds = args.tbds or Path(os.environ.get('ENCORE_TBDS', str(BUILD / 'sdk131/ios16_tbds')))
    os.environ['ENCORE_TARGET_IOS'] = args.target_ios
    os.environ['ENCORE_TARGET_CACHE'] = str(cache.resolve())
    os.environ['ENCORE_TBDS'] = str(tbds.resolve())
    os.environ['ENCORE_COMPAT_NAME'] = args.compat_name
    # build_local_compat is imported before CLI options are parsed; update its frozen module config.
    base.TARGET_IOS = args.target_ios
    base.TBDS = tbds.resolve()
    base.COMPAT_NAME = args.compat_name
    if not cache.is_file():
        parser.error(f'No target dyld cache at {cache}')
    if not (base.OPUS / 'lib/libopus.a').is_file():
        parser.error('Install Opus with brew install opus or set ENCORE_OPUS_PREFIX to its installation prefix.')

    def run(*args):
        subprocess.run(args, check=True, cwd=base.ROOT)

    swift = BUILD / 'modern/swiftrt/swift-6.4.2'
    if not all((swift / path).is_file() for path in ('include/swift/RemoteInspection/Records.h',
                                                    'stdlib/public/LLVMSupport/SmallVector.cpp',
                                                    'lib/Demangling/Demangler.cpp')):
        run('bash', SCRIPTS / 'modern/swiftrt/fetch_sources.sh')
    run(sys.executable, SCRIPTS / 'build_ios16_tbds.py', '--cache', str(cache.resolve()))
    run(sys.executable, SCRIPTS / 'build_mobile.py')
    print(BUILD / 'mobile' / (args.compat_name + '.dylib'))


if __name__ == '__main__':
    main()
