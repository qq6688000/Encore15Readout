#!/usr/bin/env python3
"""生成并修正 Swift 6.4.2 + iOS 15 目标所需的 SDK 覆盖层（幂等，不改系统 SDK）。

要解决的问题：
1. Xcode 26.3 的 MacOSX.sdk 中 Swift 接口头标记 6.2，Swift 6.4.2 编译器拒载
   → build_sdk_overlay.py 先把 638 个 .swiftinterface 头改为 6.4.2；
2. 该 SDK 的 macabi 接口只提供 arm64e / x86_64，而上游构建目标为 arm64-apple-ios15.0-macabi
   → 从 arm64e 派生 arm64 变体（83 个模块，含 _MapKit_SwiftUI、_PhotosUI_SwiftUI 等）；
3. Foundation 自带 `extension DiscreteFormatStyle where FormatInput == Duration`，
   与 Encore15Readout 的 Foundation seam 同名默认实现冲突
   → 仅移除这一个扩展块，保留协议本体与其它扩展；
4. WidgetKit 26.2 接口引用 shim 未定义的 DeveloperToolsSupport.Preview（iOS 17+）
   → 移除 WidgetKit 中 3 个 Preview 扩展块。
"""
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
MAC = Path('/Applications/Xcode.app/Contents/Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk')
OVERLAY = HERE / 'sdk-overlay/MacOSX.sdk'


def strip_block(text, marker):
    """删除包含 marker 的声明块及其紧邻上方的 @available 行，可重复调用。"""
    count = 0
    while marker in text:
        i = text.index(marker)
        start = text.rfind('@available(', 0, i)
        depth = 0
        for k in range(i + len(marker) - 1, len(text)):
            if text[k] == '{':
                depth += 1
            elif text[k] == '}':
                depth -= 1
                if depth == 0:
                    end = k + 1
                    break
        else:
            raise ValueError(f'未闭合的块: {marker}')
        text = text[:start] + text[end:]
        count += 1
    return text, count


def ensure_arm64_interfaces():
    n = 0
    for arm64e in OVERLAY.rglob('arm64e-apple-ios-macabi.swiftinterface'):
        arm64 = arm64e.with_name('arm64-apple-ios-macabi.swiftinterface')
        if arm64.exists() or arm64.is_symlink():
            continue
        text = arm64e.read_text(encoding='utf-8', errors='surrogateescape')
        text = text.replace('-target arm64e-apple-ios', '-target arm64-apple-ios')
        arm64.write_text(text, encoding='utf-8', errors='surrogateescape')
        n += 1
    return n


def patch_foundation():
    src = MAC / 'System/Library/Frameworks/Foundation.framework/Versions/C/Modules/Foundation.swiftmodule/x86_64-apple-ios-macabi.swiftinterface'
    sm = OVERLAY / 'System/Library/Frameworks/Foundation.framework/Versions/C/Modules/Foundation.swiftmodule'
    marker = 'extension Foundation.DiscreteFormatStyle where Self.FormatInput == Swift.Duration {'
    base = src.read_text(encoding='utf-8', errors='surrogateescape')
    for arch in ('arm64', 'arm64e'):
        text = base.replace('-target x86_64-apple-ios', f'-target {arch}-apple-ios')
        text = re.sub(r'// swift-compiler-version: Apple Swift version [^\n]*',
                      '// swift-compiler-version: Apple Swift version 6.4.2 (swift-6.4.2-RELEASE)', text)
        text = text.replace('-interface-compiler-version 6.2', '-interface-compiler-version 6.4')
        text, n = strip_block(text, marker)
        (sm / f'{arch}-apple-ios-macabi.swiftinterface').write_text(text, encoding='utf-8', errors='surrogateescape')
        print(f'Foundation {arch}: 移除 {n} 个 Duration 扩展')


def patch_widgetkit():
    wm = OVERLAY / 'System/iOSSupport/System/Library/Frameworks/WidgetKit.framework/Modules/WidgetKit.swiftmodule'
    marker = 'extension DeveloperToolsSupport.Preview {'
    for p in wm.glob('arm64*-apple-ios-macabi.swiftinterface'):
        text, n = strip_block(p.read_text(encoding='utf-8', errors='surrogateescape'), marker)
        p.write_text(text, encoding='utf-8', errors='surrogateescape')
        print(f'WidgetKit {p.name}: 移除 {n} 个 Preview 扩展')


def main():
    if not OVERLAY.is_dir():
        sys.exit(f'请先运行 build_sdk_overlay.py: {OVERLAY} 不存在')
    print('新增 arm64 macabi 接口:', ensure_arm64_interfaces())
    patch_foundation()
    patch_widgetkit()


if __name__ == '__main__':
    main()
