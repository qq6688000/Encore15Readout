#!/usr/bin/env python3
"""生成 Swift 6.4.2 兼容的 SDK 覆盖层（不改系统 Xcode SDK）。

Xcode 26.3 的 MacOSX.sdk 中 .swiftinterface 头部标记 Swift 6.2.3，Swift 6.4.2 编译器
因此拒绝构建 UIKit/SwiftUI/WidgetKit 模块（"this SDK is not supported by the compiler"）。
本脚本只复制并改头 594 个 .swiftinterface，其余文件（Headers、module.modulemap、
swiftmodule 二进制等）全部软链到原 SDK，零侵入。
"""
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
OVERLAY = HERE / 'sdk-overlay'
SDK = Path(subprocess.check_output(['xcrun', '--show-sdk-path'], text=True).strip())
ROOT = OVERLAY / SDK.name

VERSION_LINE = re.compile(r'// swift-compiler-version: Apple Swift version 6\.2[^\n]*')


def softlink(src, dst):
    if dst.is_symlink() or dst.exists():
        return
    dst.symlink_to(src)


def patch(text):
    text = VERSION_LINE.sub('// swift-compiler-version: Apple Swift version 6.4.2 (swift-6.4.2-RELEASE)', text)
    return text.replace('-interface-compiler-version 6.2', '-interface-compiler-version 6.4')


def mirror_frameworks(src_root, dst_root):
    if not src_root.is_dir():
        return
    dst_root.mkdir(parents=True, exist_ok=True)
    count = 0
    for fw in sorted(src_root.iterdir()):
        if not fw.is_dir():
            continue
        d = dst_root / fw.name
        d.mkdir(parents=True, exist_ok=True)
        for item in fw.iterdir():
            if item.name != 'Modules':
                softlink(item, d / item.name)
                continue
            m = d / 'Modules'
            m.mkdir(exist_ok=True)
            for mod in sorted(item.iterdir()):
                if mod.is_dir() and mod.suffix == '.swiftmodule':
                    dm = m / mod.name
                    dm.mkdir(exist_ok=True)
                    for f in mod.iterdir():
                        if f.suffix == '.swiftinterface':
                            text = patch(f.read_text(encoding='utf-8', errors='surrogateescape'))
                            (dm / f.name).write_text(text, encoding='utf-8', errors='surrogateescape')
                            count += 1
                        else:
                            softlink(f, dm / f.name)
                else:
                    softlink(mod, m / mod.name)
    return count


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    for item in SDK.iterdir():
        if item.name != 'System':
            softlink(item, ROOT / item.name)
    system = ROOT / 'System'
    system.mkdir(exist_ok=True)
    for item in (SDK / 'System').iterdir():
        if item.name != 'iOSSupport':
            softlink(item, system / item.name)
    ios = system / 'iOSSupport'
    ios.mkdir(exist_ok=True)
    for item in (SDK / 'System/iOSSupport').iterdir():
        if item.name != 'System':
            softlink(item, ios / item.name)
    ios_lib = ios / 'System/Library'
    ios_lib.mkdir(parents=True, exist_ok=True)
    for item in (SDK / 'System/iOSSupport/System/Library').iterdir():
        if item.name not in ('Frameworks', 'PrivateFrameworks'):
            softlink(item, ios_lib / item.name)
    n1 = mirror_frameworks(SDK / 'System/iOSSupport/System/Library/Frameworks',
                           ios_lib / 'Frameworks')
    n2 = mirror_frameworks(SDK / 'System/iOSSupport/System/Library/PrivateFrameworks',
                           ios_lib / 'PrivateFrameworks')
    n3 = mirror_frameworks(SDK / 'System/Library/Frameworks',
                           system / 'Library/Frameworks')
    n4 = mirror_frameworks(SDK / 'System/Library/PrivateFrameworks',
                           system / 'Library/PrivateFrameworks')
    print(f'SDK 覆盖层就绪: {ROOT}（改头 {n1+n2+n3+n4} 个 .swiftinterface，其余软链到原 SDK）')


if __name__ == '__main__':
    main()
