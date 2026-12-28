#!/usr/bin/env python3
"""从 pristine 上游源码生成 iOS 15 支线工作树（不修改上游基线）。

用法：python3 prepare.py
输出：工作树/（每次从 上游源码/ 全量重建，幂等）
"""
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
SRC = HERE / '上游源码'
DST = HERE / '工作树'

# 逐条对应上游源码中经 grep 核实的 iOS 16 版本硬编码（0d7d2ccf）
REPLACEMENTS = [
    # 1. Mac Catalyst 编译目标（build_local_compat.py 全量 / tweak/build.py 拼接 architecture）
    ('apple-ios16.0-macabi', 'apple-ios15.0-macabi'),
    # 2. target_platform(device=True) 写死 LC_BUILD_VERSION minos = 0x100000 (16.0)
    ('(2, 0x100000) if device else (1, 0xd0000)',
     '(2, 0xF0000) if device else (1, 0xd0000)'),
    # 3. 设备 dyld shared cache 与自动生成的 tbd 符号表目录
    ('ios16-cache/dyld_shared_cache_arm64', 'ios15-cache/dyld_shared_cache_arm64e'),
    ('build/sdk131/ios16_tbds', 'build/sdk131/ios15_tbds'),
    ('/private/tmp/ios16_tbds', '/private/tmp/ios15_tbds'),
    ('ENCORE_IOS16_TBDS', 'ENCORE_IOS15_TBDS'),
    # 4. 兼容库 install name 与补丁引擎识别名
    ('EncoreApps16', 'EncoreApps15'),
    # 5. Sileo 依赖与安装前内核版本检查（iOS 15 = Darwin 20；放行 Darwin 21 兼容内核版本伪装/越狱环境）
    ('firmware (>= 16.0)', 'firmware (>= 15.0)'),
    ('22.*) exit 0 ;;', '20.*|21.*) exit 0 ;;'),
    ('Enforce the iOS 16 range', 'Enforce the iOS 15 range'),
    ('Encore Lite needs iOS 16. Could not determine the kernel version.',
     'Encore Lite needs iOS 15. Could not determine the kernel version.'),
    ('Encore Lite needs iOS 16 (Darwin 22). Detected Darwin $release.',
     'Encore Lite needs iOS 15 (Darwin 20/21). Detected Darwin $release.'),
    # 6. 报错文案
    ('Expected an iOS 16 declaration', 'Expected an iOS 15 declaration'),
    ('iOS 16 does not have:', 'iOS 15 does not have:'),
    ('main iOS 16 dyld shared cache file', 'main iOS 15 dyld shared cache file'),
    ('No iOS 16 cache at', 'No iOS 15 cache at'),
    # 7. iOS 15 target 编译面向更新系统的 shim，禁用编译期可用性检查
    ("common = ['swiftc', '-sdk', sdk, '-O', '-whole-module-optimization', '-enable-library-evolution', '-parse-as-library']",
     "common = ['swiftc', '-sdk', sdk, '-O', '-whole-module-optimization', '-enable-library-evolution', '-parse-as-library', '-Xfrontend', '-disable-availability-checking']"),
    ("flags = ['swiftc', '-sdk', sdk, '-module-name', module, '-parse-as-library', '-emit-object']",
     "flags = ['swiftc', '-sdk', sdk, '-module-name', module, '-parse-as-library', '-emit-object', '-Xfrontend', '-disable-availability-checking']"),
    ("'-parse-as-library', '-target-cpu', 'apple-a9', '-Xfrontend', '-disable-autolink-framework', '-Xfrontend', 'ActivityKit']",
     "'-parse-as-library', '-target-cpu', 'apple-a9', '-Xfrontend', '-disable-autolink-framework', '-Xfrontend', 'ActivityKit', '-Xfrontend', '-disable-availability-checking']"),
    ("'-parse-as-library', '-D', 'ENCORE_MOBILE', '-D', 'ENCORE_MODERN', '-target-cpu', 'apple-a9']",
     "'-parse-as-library', '-D', 'ENCORE_MOBILE', '-D', 'ENCORE_MODERN', '-target-cpu', 'apple-a9', '-Xfrontend', '-disable-availability-checking']"),
    # 8. 用 PATH 前置的 Swift 6.4.2 工具链全量编译（原生支持 Module::Type 语法）
    ("'xcrun', 'swiftc'", "'swiftc'"),
    # 9. 注入 dylib 的 iOS 16 版本守卫：iOS 15.5 上必须放行，否则伪装/安装/下载全不生效
    ('strncmp(version, "16.", 3)', 'strncmp(version, "15.", 3)'),
    ('majorVersion == 16) hookPages()', 'majorVersion >= 15) hookPages()'),
    ('if (major != 16 && major != 17) return;', 'if (major < 15) return;'),
    ('if (major == 16 && [NSBundle.mainBundle.bundleIdentifier',
     'if (major == 15 && [NSBundle.mainBundle.bundleIdentifier'),
    ('if (NSProcessInfo.processInfo.operatingSystemVersion.majorVersion != 16) return;',
     'if (NSProcessInfo.processInfo.operatingSystemVersion.majorVersion < 15) return;'),
    # iOS 15 没有 InstalledContentLibrary，MIBundle 相关类在 MobileInstallation / installd 内
    ('dlopen("/System/Library/PrivateFrameworks/InstalledContentLibrary.framework/InstalledContentLibrary", RTLD_LAZY);',
     'dlopen("/System/Library/PrivateFrameworks/InstalledContentLibrary.framework/InstalledContentLibrary", RTLD_LAZY);\n'
     '    dlopen("/System/Library/PrivateFrameworks/MobileInstallation.framework/MobileInstallation", RTLD_LAZY);'),
    # 10. 注入自检标记：三个 dylib 一旦被 dyld 真正加载，就向 encore-patch.log
    # 追加一行 [inject] <name> loaded，导出的日志包能直接证明注入是否生效。
    ('__attribute__((constructor)) static void start(void) {\n'
     '    // Nothing at all while the App Store',
     '__attribute__((constructor)) static void start(void) {\n'
     '    { FILE *__f = fopen("/var/log/encore-patch.log", "a"); if (__f) { fprintf(__f, "[inject] EncoreInstaller in %s\\n", getprogname()); fclose(__f); } }\n'
     '    // Nothing at all while the App Store'),
    ('if (sysctlbyname("kern.osproductversion", version, &size, NULL, 0) || strncmp(version, "15.", 3)) return;',
     '{ FILE *__f = fopen("/var/log/encore-patch.log", "a"); if (__f) { fprintf(__f, "[inject] EncoreStore in %s\\n", getprogname()); fclose(__f); } }\n'
     '    if (sysctlbyname("kern.osproductversion", version, &size, NULL, 0) || strncmp(version, "15.", 3)) return;'),
    ('@autoreleasepool {\n'
     '        if (NSProcessInfo.processInfo.operatingSystemVersion.majorVersion < 15) return;',
     '@autoreleasepool {\n'
     '        { FILE *__f = fopen("/var/log/encore-patch.log", "a"); if (__f) { fprintf(__f, "[inject] EncoreLaunch in %s\\n", getprogname()); fclose(__f); } }\n'
     '        if (NSProcessInfo.processInfo.operatingSystemVersion.majorVersion < 15) return;'),
]

# SDK 覆盖层由 build_sdk_overlay.py 生成，只改 .swiftinterface 编译器版本头，其余软链到系统 SDK
OVERLAY_SDK = str((HERE / 'sdk-overlay/MacOSX.sdk').resolve())
SDK_EXPR = "subprocess.check_output(['xcrun', '--show-sdk-path'], text=True).strip()"
REPLACEMENTS.extend([
    (f'Path({SDK_EXPR})', f"Path('{OVERLAY_SDK}')"),
    (SDK_EXPR, f"'{OVERLAY_SDK}'"),
])

TEXT_SUFFIXES = {'.py', '.m', '.mm', '.h', '.c', '.cpp', '.hpp', '.s', '.sh', '.swift',
                 '.md', '.txt', '.plist', '.strings', '.tbd', '.json', 'control',
                 'preinst', 'postinst', 'prerm', 'postrm'}


def main():
    if not SRC.is_dir():
        sys.exit(f'缺少上游基线: {SRC}')
    # 覆盖式同步而非删除重建：幂等且避免触发批量删除保护
    shutil.copytree(SRC, DST, symlinks=True, dirs_exist_ok=True)

    # older16 是 iOS 16.0-16.3 的缺 API 补丁起点，复制成 older15 供后续扩充
    older16 = DST / 'shims/older16'
    if older16.is_dir():
        shutil.copytree(older16, DST / 'shims/older15', dirs_exist_ok=True)

    counts = {old: 0 for old, _ in REPLACEMENTS}
    for path in sorted(DST.rglob('*')):
        if not path.is_file() or path.suffix not in TEXT_SUFFIXES and path.name not in (
                'control', 'preinst', 'postinst', 'prerm', 'postrm', 'Makefile'):
            continue
        try:
            text = path.read_text(encoding='utf-8')
        except UnicodeDecodeError:
            continue
        new = text
        for old, rep in REPLACEMENTS:
            if old in new:
                counts[old] += new.count(old)
                new = new.replace(old, rep)
        if new != text:
            path.write_text(new, encoding='utf-8')

    total = sum(counts.values())
    print(f'已生成 {DST.relative_to(HERE)}，共 {total} 处版本参数化替换：')
    for old, n in counts.items():
        if n:
            print(f'  {n:3d}  {old}')
    if not total:
        sys.exit('替换数为 0，检查上游基线是否已被改动')


if __name__ == '__main__':
    main()
