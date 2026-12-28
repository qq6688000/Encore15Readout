#!/usr/bin/env python3
"""只读检查 Encore Lite 完整版移植到 iOS 15.5 所需输入；不编译、不访问设备。"""
from pathlib import Path
import argparse
import os
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
TARGET = 'iOS 15.5 / 19F77 / Darwin 21.5.0 / iPhone14,3(A15) / RootHide'
REQUIRED_OUTPUTS = [
    'mobile/EncoreApps15.dylib', 'observation/libswiftObservation.dylib',
    'synchronization/libswiftSynchronization.dylib', 'swift-darwin/libswift_errno.dylib',
    'swift-darwin/libswift_stdio.dylib', 'swift-signal/libswift_signal.dylib',
    'image-playground/ImagePlayground', 'contacts/ContactProvider',
    'decrypt/ipadecrypt-helper-arm64', 'widget-memory/encore-widget-memory',
    'uikit/EncoreUIKit16.dylib', 'app/EncoreLite.app/EncoreLite',
    'tweak/host/encore-patch',
]
REQUIRED_EXPORTS = [
    '/System/Library/Frameworks/SwiftUI.framework/SwiftUI',
    '/System/Library/Frameworks/UIKit.framework/UIKit',
    '/System/Library/Frameworks/WidgetKit.framework/WidgetKit',
    '/System/Library/Frameworks/StoreKit.framework/StoreKit',
    '/usr/lib/swift/libswiftNetwork.dylib',
    '/usr/lib/swift/libswiftUIKit.dylib',
]


def tool(name):
    return shutil.which(name) or '缺失'


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--cache', type=Path, default=None, help='iOS 15.5 IPSW 解出的主 dyld_shared_cache 文件')
    ap.add_argument('--sdk', type=Path, default=None, help='iOS 15.x SDK 根目录（只作工具链输入检查）')
    args = ap.parse_args()
    cache = args.cache or (Path(os.environ['ENCORE_IOS15_CACHE']) if os.getenv('ENCORE_IOS15_CACHE') else ROOT / 'local/ios15.5/dyld_shared_cache_arm64e')
    sdk = args.sdk or (Path(os.environ['ENCORE_IOS15_SDK']) if os.getenv('ENCORE_IOS15_SDK') else None)
    build = ROOT / 'build'
    print('目标：' + TARGET)
    print('\n[输入状态]')
    if cache.is_file():
        with cache.open('rb') as stream:
            head = stream.read(32)
        print(f'cache 主文件：存在 {cache}；magic={head[:16]!r}')
        subs = sorted(p for p in cache.parent.glob(cache.name + '.*') if not p.name.endswith(('.symbols', '.map', '.atlas')))
        print(f'cache 子文件：{len(subs)} 个；必须与主文件同目录一并提供')
        try:
            sys.path.insert(0, str(ROOT / 'scripts/modern/relink27'))
            import dsc
            parsed = dsc.Cache(str(cache))
            print(f'cache 解析：成功，images={len(parsed.images)}')
            paths = set(parsed.by_path)
            for p in REQUIRED_EXPORTS:
                print(('有  ' if p in paths else '缺  ') + p)
        except Exception as exc:
            print(f'cache 解析：失败（格式/依赖待处理）：{type(exc).__name__}: {exc}')
    else:
        print(f'cache 主文件：缺失 {cache}')
    if sdk:
        print(f'SDK：{sdk}（存在={sdk.exists()}）')
    else:
        print('SDK：未指定；GitHub macOS runner 可装公开 iPhoneOS 15.6 SDK，但 SDK 版本不等于 15.5 runtime cache')
    print('主机工具：' + ', '.join(f'{x}={tool(x)}' for x in ('xcrun', 'swiftc', 'clang', 'ldid', 'python3', 'git')))
    opus = Path(os.getenv('ENCORE_OPUS_PREFIX', '/opt/homebrew/opt/opus'))
    print(f'Opus：{opus / "include"} 与 {opus / "lib/libopus.a"} 均需提供（存在={ (opus / "lib/libopus.a").is_file() }）')
    print('\n[完整 package 组件输入]')
    for name in REQUIRED_OUTPUTS:
        p = build / name
        print(('已生成  ' if p.exists() else '待生成  ') + str(p.relative_to(ROOT)))
    print('\n[必须先改的上游限制]')
    checks = {
        'tweak/package/control': r'firmware\s*\(>=\s*16\.0\)',
        'tweak/package/preinst': r'22\.\*\)|Darwin 22',
        'scripts/build_local_compat.py': r'ios16\.0-macabi|ios16_tbds',
        'scripts/build_mobile.py': r'ios16_tbds|iOS 16',
        'tweak/build.py': r'ios16\.0-macabi|EncoreApps16',
    }
    for rel, pattern in checks.items():
        text = (ROOT / rel).read_text(errors='replace')
        hits = [f'{i}:{line.strip()[:150]}' for i, line in enumerate(text.splitlines(), 1) if re.search(pattern, line, re.I)]
        print(f'{rel}: {len(hits)} 个 iOS 16 假设')
        for hit in hits[:5]:
            print('  ' + hit)
    print('\n结论：此检查不生成兼容库或 deb。缺 iOS 15.5 cache / SDK 或任一模块未完成时，不得改包门槛后宣称完整运行。')


if __name__ == '__main__':
    main()
