#!/usr/bin/env python3
"""从 工作树/tweak 重编三个注入 dylib，放开 iOS 15 版本守卫并预处理 iOS 15 依赖。

上游 0.4.14 的 EncoreInstaller / EncoreStore / EncoreLaunch 构造函数里写死了
「majorVersion == 16 / strncmp("16.")」守卫，iOS 15.5 上直接 return，伪装、
下载、安装检查与 SpringBoard 启动适配全部不生效。prepare.py 已从源码层把守卫
改为 iOS 15 放行，并重编出本脚本输出的 universal dylib。
"""
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
WORK = ROOT / '工作树'
OUT = HERE / 'rebuilt'
SDK = ROOT / 'sdk-overlay/MacOSX.sdk'
SUPPORT = SDK / 'System/iOSSupport/'
FLAGS = ['-O2', '-Wall', '-Wno-missing-field-initializers', '-framework', 'Foundation', '-lz']
UIKIT = ['-iframework', str(SUPPORT / 'System/Library/Frameworks'),
         '-isystem', str(SUPPORT / 'usr/include'), '-framework', 'UIKit']

TARGETS = [
    ('installer/EncoreInstaller.m', 'EncoreInstaller.dylib', []),
    ('launch/EncoreLaunch.m', 'EncoreLaunch.dylib', []),
    ('store/EncoreStore.m', 'EncoreStore.dylib', [*UIKIT, '-framework', 'QuartzCore']),
]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for src, name, extra in TARGETS:
        source = WORK / 'tweak' / src
        if not source.is_file():
            sys.exit(f'缺少源码: {source}')
        parts = []
        for arch, cpu in (('arm64', 'apple-a9'), ('arm64e', 'apple-a12')):
            part = OUT / f'{name}.{arch}'
            subprocess.run([
                'clang', '-target', f'{arch}-apple-ios15.0-macabi',
                '-isysroot', str(SDK), f'-mcpu={cpu}', '-fobjc-arc',
                str(source), '-dynamiclib', '-install_name',
                f'/Library/MobileSubstrate/DynamicLibraries/{name}',
                *FLAGS, *extra, '-o', str(part),
            ], check=True)
            subprocess.run(['strip', '-x', str(part)], check=True)
            # 上游 apple_platform.target_platform(device=True) 会把
            # -target ...-macabi 产出的 platform 6 (Mac Catalyst) 归一化成
            # platform 2 (iOS)，并把 Versions/A|C 与 /System/iOSSupport 路径
            # 改回设备规范路径；漏掉这一步 dyld 不会把 dylib 注入 iOS 进程。
            sys.path.insert(0, str(WORK / 'scripts'))
            from apple_platform import target_platform
            target_platform(part, device=True)
            parts.append(part)
        dest = OUT / name
        subprocess.run(['lipo', '-create', *map(str, parts), '-output', str(dest)], check=True)
        # Mac Catalyst SDK 的 umbrella 依赖带 Versions/A 和 /System/iOSSupport 前缀，
        # iOS 15 dyld shared cache 里没有这些路径，必须改成设备上的规范路径。
        for old, new in (
            ('/System/Library/Frameworks/Foundation.framework/Versions/C/Foundation',
             '/System/Library/Frameworks/Foundation.framework/Foundation'),
            ('/System/Library/Frameworks/CoreFoundation.framework/Versions/A/CoreFoundation',
             '/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation'),
            ('/System/Library/Frameworks/QuartzCore.framework/Versions/A/QuartzCore',
             '/System/Library/Frameworks/QuartzCore.framework/QuartzCore'),
            ('/System/iOSSupport/System/Library/Frameworks/UIKit.framework/Versions/A/UIKit',
             '/System/Library/Frameworks/UIKit.framework/UIKit'),
        ):
            r = subprocess.run(['install_name_tool', '-change', old, new, str(dest)],
                               capture_output=True, text=True)
            if r.returncode and old not in subprocess.check_output(['otool', '-L', str(dest)], text=True):
                continue
            if r.returncode:
                raise RuntimeError(f'{name}: install_name_tool -change {old} 失败: {r.stderr}')
        subprocess.run(['ldid', '-S', str(dest)], check=True)
        subprocess.run(['codesign', '-f', '-s', '-', str(dest)], check=True,
                       stdout=subprocess.DEVNULL)
        for p in parts:
            p.unlink()
        print('rebuilt', dest.name)

    # 重绑 iOS 15 ARC ABI 符号并把 minos/sdk 降到 15.0
    sys.path.insert(0, str(HERE))
    from patch_app import patch as patch_macho
    from align_sdk15 import patch_file as align_sdk15
    for _, name, _ in TARGETS:
        p = OUT / name
        patch_macho(p)
        align_sdk15(p)
        subprocess.run(['ldid', '-S', str(p)], check=True)
        subprocess.run(['codesign', '-f', '-s', '-', str(p)], check=True,
                       stdout=subprocess.DEVNULL)


if __name__ == '__main__':
    main()
