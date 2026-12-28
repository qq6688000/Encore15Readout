#!/usr/bin/env python3
"""以官方 Encore Lite 0.4.14 (arm64e) deb 为基线，替换 iOS 15 兼容库并生成 rootless deb 布局。

- 兼容库：工作树/build/mobile/EncoreApps15.dylib（本机编译，minos 15.0）
- 等长替换基线二进制中的 EncoreApps16 -> EncoreApps15（12 字节，Mach-O 布局不变）
- 同主线裁剪 widget-memory 常驻轮询与 EncoreCellular(CommCenter 注入)，保留 decrypt helper
- 打包走 Theos 自带 dm.pl（make package），不依赖 dpkg-deb
"""
from pathlib import Path
import hashlib
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
SRC = (HERE / '../EncoreLite-Safe/上游基线/dev.px86.encore-lite_0.4.14_iphoneos-arm64e.deb').resolve()
COMPAT = HERE / 'Encore15Readout/build/mobile/EncoreApps15.dylib'
WORK = HERE / '工作树'
STAGE = HERE / '.stage'
LAYOUT = HERE / 'layout'
DEBIAN = LAYOUT / 'DEBIAN'
EXPECT_SHA256 = '25afc191f5e2bfe3e628ec8eed9b036b6e9e8aea9b7d9ff5c7747c70f66d36a3'
PKG = 'local.muzi.encore-lite-safe15'
VERSION = '0.4.14-15.3'

REMOVE = [
    'Library/LaunchDaemons/dev.encore.widget-memory.plist',
    'usr/libexec/encore-lite/widget-memory',
    'Library/MobileSubstrate/DynamicLibraries/EncoreCellular.dylib',
    'Library/MobileSubstrate/DynamicLibraries/EncoreCellular.plist',
]

CONTROL = """Package: local.muzi.encore-lite-safe15
Name: Encore Lite iOS 15 精简版
Version: 0.4.14-15.3
Architecture: iphoneos-arm64e
Section: Tweaks
Maintainer: muzi <local@localhost>
Author: px86 与本地 iOS 15 移植
Depends: firmware (>= 15.0), ellekit, ai.akemi.appsyncunified | xyz.cypwn.appsyncunified | net.angelxwind.appsyncunified | com.dao.appsyncunified, ldid, launchctl
Description: Encore Lite 0.4.14 的 iOS 15 移植精简版。
 用 iOS 15 dyld shared cache 重建兼容库 EncoreApps15.dylib（minos 15.0），
 并按 iOS 15.5 真实导出表重绑 Swift overlay 导入（libswiftCloudKit / libswiftFoundation 等），
 其余组件逐字节取自官方 0.4.14，不含 0.5.x 的 appstored 全请求 UA 改写。
 EncoreInstaller 在 installd 侧拒绝 App Store 用同版本加密原包覆盖已打补丁的 App，
 避免酷安等 iOS 18 应用反复回滚为「仍处于加密状态」。
 仅移除常驻 widget-memory 轮询守护进程与 CommCenter 电话面注入。
 保留按应用粒度打补丁（含必需的 decrypt 解密 helper）与导出独立 IPA 能力。
 安装前请先在 Sileo 卸载官方 dev.px86.encore-lite 或主线 0.4.14-2 / -15.1 / -15.2。
"""


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def trim_script(name, text):
    """与主线 0.4.14-2 保持一致：不触碰 CommCenter，不加载已移除的 widget-memory。"""
    if name == 'postinst':
        text = text.replace(' TestFlight CommCenter installcoordinationd',
                            ' TestFlight installcoordinationd')
        text = text.replace('for job in dev.encore.widget-memory dev.encore.patch;',
                            'for job in dev.encore.patch;')
        text = text.replace(
            '# Load the new hooks into the installer and the App Store service, then start both jobs. Newer apps that are already\n'
            '# installed are adapted right away.',
            '# 重启安装相关进程使 hook 生效，并启动补丁守护进程。\n'
            '# 优化：不触碰 CommCenter，不加载已移除的 widget-memory。')
        # iOS 15 RootHide 的 jbroot /private/var/tmp 由 root 创建且带 sticky bit，
        # 控制 App（mobile）unlink / open 开关标记会返回 EPERM。规范化权限并清掉
        # root 遗留的开关文件，让「App Store 兼容模式」「自动更新补丁」可读可写。
        text = text.replace('mkdir -p /var/log\n',
                            'mkdir -p /var/log /private/var/tmp/encore-choices\n'
                            'chmod 0777 /private/var/tmp /private/var/tmp/encore-choices\n'
                            'rm -f /private/var/tmp/encore-installer.off /private/var/tmp/encore-choices/.manual\n'
                            'chmod 0666 /var/log/encore-patch.log /private/var/tmp/encore-launch.plist 2>/dev/null || true\n')
    elif name == 'prerm':
        text = text.replace('for job in dev.encore.patch dev.encore.widget-memory;',
                            'for job in dev.encore.patch;')
    elif name == 'postrm':
        text = text.replace(' TestFlight CommCenter installcoordinationd',
                            ' TestFlight installcoordinationd')
    return text


def main():
    if not SRC.is_file():
        sys.exit(f'缺少官方基线 deb: {SRC}')
    if sha256(SRC) != EXPECT_SHA256:
        sys.exit('官方基线 deb 校验失败，停止构建')
    if not COMPAT.is_file():
        sys.exit(f'缺少 iOS 15 兼容库: {COMPAT}')

    data = COMPAT.read_bytes()
    if b'EncoreApps15' not in data:
        sys.exit('兼容库缺少 EncoreApps15 标识（install_name），停止构建')
    # shim 内的兼容库路径匹配字符串仍写 EncoreApps16，等长替换为 EncoreApps15（12→12 字节）
    data = data.replace(b'EncoreApps16', b'EncoreApps15')

    STAGE.mkdir(exist_ok=True)
    subprocess.run(['bsdtar', '-xf', str(SRC), '-C', str(STAGE)], check=True)
    subprocess.run(['bsdtar', '-xf', str(STAGE / 'control.tar.xz'), '-C', str(STAGE)], check=True)
    subprocess.run(['bsdtar', '-xf', str(STAGE / 'data.tar.xz'), '-C', str(STAGE)], check=True)

    installer = STAGE / 'Library/MobileSubstrate/DynamicLibraries/EncoreInstaller.dylib'
    if b'withStoreAgent' in installer.read_bytes():
        sys.exit('基线 EncoreInstaller 含 withStoreAgent，拒绝构建')

    (DEBIAN).mkdir(parents=True, exist_ok=True)
    payload = []
    replaced = []
    for path in sorted(STAGE.rglob('*')):
        if not path.is_file():
            continue
        rel = path.relative_to(STAGE).as_posix()
        if rel in ('control', 'md5sums', 'preinst', 'postinst', 'prerm', 'postrm',
                   'debian-binary', 'control.tar.xz', 'data.tar.xz'):
            continue
        if rel in REMOVE:
            continue
        if rel == 'usr/lib/encore-lite/EncoreApps16.dylib':
            rel = 'usr/lib/encore-lite/EncoreApps15.dylib'
            content = data
            replaced.append(rel)
        else:
            content = path.read_bytes()
            if b'EncoreApps16' in content:
                content = content.replace(b'EncoreApps16', b'EncoreApps15')
                replaced.append(rel)
            if rel == 'usr/bin/encore-patch':
                # Metallib 重编译目标（metallib.cpp:1066）与导出 IPA 的最低系统版本（main.mm:1860）
                # 均为 iOS 16.7 硬编码，等长降到 15.0，避免 iOS 15 上 Metal 转换/安装失败
                content = content.replace(b'air64-apple-ios16.7.0', b'air64-apple-ios15.0.0')
                content = content.replace(b'\x0016.7\x00', b'\x0015.0\x00')
        if len(content) != path.stat().st_size and rel != 'usr/lib/encore-lite/EncoreApps15.dylib':
            sys.exit(f'非等长替换，中止: {rel}')
        dest = LAYOUT / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content)
        dest.chmod(path.stat().st_mode & 0o7777)
        payload.append((rel, path.stat().st_mode & 0o7777))

    old_compat = LAYOUT / 'usr/lib/encore-lite/EncoreApps16.dylib'
    if old_compat.exists():
        old_compat.unlink()

    # 2026-12-28: 上游三个注入 dylib 的构造函数写死了 iOS 16 版本守卫
    # （EncoreInstaller: major != 16 && major != 17 / hookPages major == 16；
    #  EncoreStore: kern.osproductversion "16."；EncoreLaunch: major != 16），
    # 在 iOS 15.5 上直接 return，导致 App Store 版本伪装、下载与安装检查全部失效。
    # prepare.py 已从源码放开守卫，rebuild_tweaks.py 重编出 universal 产物，
    # 且使用经典 ARC ABI（无 iOS 16 独有 _objc_*_xN 符号），无需 libobjc15。
    sys.path.insert(0, str(HERE / 'objc15-compat'))
    from weaken_swift_deps import patch as weaken_swift_deps
    for name in ('EncoreInstaller.dylib', 'EncoreStore.dylib', 'EncoreLaunch.dylib'):
        rel = 'Library/MobileSubstrate/DynamicLibraries/' + name
        dest = LAYOUT / rel
        dest.write_bytes((HERE / 'objc15-compat' / 'rebuilt' / name).read_bytes())
        dest.chmod(0o755)
    # EncoreApps15.dylib 对 /usr/lib/swift/Charts 与 /usr/lib/swift/_PhotosUI_SwiftUI
    # 是强依赖，两者均为 iOS 16 新增且 iOS 15 上无任何未定义符号需要它们；
    # 改成弱依赖，避免打补丁后的 App 在 iOS 15 上 dyld 直接中止。
    compat_path = LAYOUT / 'usr/lib/encore-lite/EncoreApps15.dylib'
    weakened = weaken_swift_deps(compat_path)
    if weakened:
        subprocess.run(['codesign', '-f', '-s', '-', str(compat_path)], check=True,
                       stdout=subprocess.DEVNULL)
        print('EncoreApps15 弱依赖化:', ', '.join(weakened))
    # 2026-12-28: iOS 16 把 Swift 符号从 /usr/lib/swift/libswift*.dylib 挪进了主 framework。
    # 兼容库按 iOS 16 布局链接后，在 iOS 15 上 dyld 会因 CloudKit/Foundation 等缺失符号中止：
    #   Symbol not found: _$sSo10CKDatabaseC8CloudKitE14DatabaseChangeO12ModificationVMn
    # 按 iOS 15.5 dyld shared cache 的真实导出表，把 bind opcode 与 nlist ordinal 重绑到
    # 实际 provider（libswiftCloudKit / libswiftFoundation / UIKitCore / libsystem_c），
    # 其余 iOS 15 确实不存在的符号一律弱导入，杜绝 dyld 启动中止。
    from retarget_compat_imports import main as retarget_compat
    sys.argv = [sys.argv[0], str(compat_path)]
    retarget_compat()
    subprocess.run(['codesign', '-f', '-s', '-', str(compat_path)], check=True,
                   stdout=subprocess.DEVNULL)

    # 官方组件由 iOS 16+ SDK 编译（minos 16.0 / sdk 27.0），并引用 iOS 15 libobjc
    # 不存在的 30 个 ARC ABI 符号。统一对包内 Mach-O 降级并重绑 chained fixups，
    # 随每个引用它的二进制同目录分发 libobjc15.dylib，ldid 重签并保留原 entitlements。
    sys.path.insert(0, str(HERE / 'objc15-compat'))
    from patch_app import patch as patch_macho, DYLIB_BASENAME

    entitlements = HERE / 'objc15-compat' / 'encorelite.entitlements'
    for rel, mode in list(payload):
        path = LAYOUT / rel
        with path.open('rb') as fh:
            magic = fh.read(4)
        # 2026-12-28: 之前只处理 thin arm64e，漏掉了 EncoreInstaller / EncoreLaunch /
        # EncoreStore 三个 universal fat 注入 dylib；它们仍引用 iOS 15 libobjc 不存在的
        # 30 个 ARC ABI 符号，dyld 无法加载进 installd/appstored/AppStore/SpringBoard，
        # 导致 App Store 版本伪装完全失效、控制 App 也枚举不到需补丁的 App。
        if magic not in (b'\xcf\xfa\xed\xfe', b'\xca\xfe\xba\xbe'):
            continue
        plist = path.parent / 'Info.plist' if path.name == 'EncoreLite' else None
        # 必须在修改 Mach-O 前从原始签名提取 entitlements，否则签名失效
        ents = subprocess.run(['ldid', '-e', str(path)], capture_output=True, text=True)
        ent_path = None
        if ents.returncode == 0 and '<dict>' in ents.stdout and '<key>' in ents.stdout:
            import tempfile
            with tempfile.NamedTemporaryFile('w', suffix='.ents', delete=False) as ef:
                ef.write(ents.stdout)
                ent_path = ef.name
        need, modified = patch_macho(path, plist)
        if not modified:
            if ent_path:
                Path(ent_path).unlink()
            continue
        subprocess.run(['ldid', '-S' + (ent_path or ''), str(path)], check=True)
        if ent_path:
            Path(ent_path).unlink()
        if need:
            sibling = path.parent / DYLIB_BASENAME
            shutil.copy2(HERE / 'objc15-compat' / DYLIB_BASENAME, sibling)
            rel_sib = sibling.relative_to(LAYOUT).as_posix()
            payload = [(r, m) for r, m in payload if r != rel_sib]
            payload.append((rel_sib, 0o755))
        if rel == 'Applications/EncoreLite.app/EncoreLite':
            # 控制 App 需要读写 jbroot /private/var/tmp 的开关标记与日志；
            # iOS 15 RootHide 下无沙箱豁免会返回 EPERM（Operation not permitted）。
            # 用 codesign ad hoc + --entitlements 而非 ldid 旧签名，确保签名与权限都被识别。
            subprocess.run(['codesign', '-f', '-s', '-', '--entitlements', str(entitlements), str(path)],
                           check=True, stdout=subprocess.DEVNULL)

    # 所有 Mach-O（含 universal fat 每个 slice）的 LC_BUILD_VERSION.minos/sdk 全部对齐
    # 到 iOS 15.0：此前 patch_app.py 只降 minos、保留 sdk 27.0/26.2，且跳过了三个
    # universal tweak dylib（minos 仍为 16.0）；iOS 15 的 dyld/libobjc 会按 SDK 版本
    # 决定部分运行时 ABI 行为，必须全部统一，避免类对象指针 PAC 校验路径错配。
    from align_sdk15 import patch_file as align_sdk15
    sdk_aligned = []
    for rel, mode in list(payload):
        path = LAYOUT / rel
        if path.name == DYLIB_BASENAME:
            continue
        magic = path.read_bytes()[:4]
        if magic not in (b'\xcf\xfa\xed\xfe', b'\xca\xfe\xba\xbe'):
            continue
        ents = subprocess.run(['ldid', '-e', str(path)], capture_output=True, text=True)
        ent_path = None
        if ents.returncode == 0 and '<dict>' in ents.stdout and '<key>' in ents.stdout:
            import tempfile
            with tempfile.NamedTemporaryFile('w', suffix='.ents', delete=False) as ef:
                ef.write(ents.stdout)
                ent_path = ef.name
        n = align_sdk15(path)
        if n:
            if rel == 'Applications/EncoreLite.app/EncoreLite':
                subprocess.run(['codesign', '-f', '-s', '-', '--entitlements', str(entitlements), str(path)],
                               check=True, stdout=subprocess.DEVNULL)
            elif rel == 'usr/lib/encore-lite/EncoreApps15.dylib':
                # 兼容库原为 Apple ad hoc 签名，ldid -S 会把它变成 codesign -v 不认的旧签名
                subprocess.run(['codesign', '-f', '-s', '-', str(path)], check=True,
                               stdout=subprocess.DEVNULL)
            else:
                subprocess.run(['ldid', '-S' + (ent_path or ''), str(path)], check=True)
            sdk_aligned.append(f'{rel}({n})')
        if ent_path:
            Path(ent_path).unlink()
    print('SDK 对齐 15.0:', ', '.join(sdk_aligned))

    for name in ('control', 'preinst', 'postinst', 'prerm', 'postrm'):
        if name == 'control':
            (DEBIAN / name).write_text(CONTROL)
            continue
        if name == 'preinst':
            # 工作树模板中的 @ROOT@ 是上游打包占位符；官方 rootless deb 中替换为空，
            # 路径由 rootless dpkg 自动重定位到 jbroot。
            content = (WORK / 'tweak/package/preinst').read_text().replace('@ROOT@', '')
        elif name in ('postinst', 'prerm', 'postrm'):
            content = trim_script(name, (STAGE / name).read_text())
        else:
            content = (STAGE / name).read_text()
        (DEBIAN / name).write_text(content)
        (DEBIAN / name).chmod(0o755)

    # 清理不再被引用的 libobjc15.dylib 副本：重编后的三个注入 dylib 使用经典 ARC ABI，
    # 不再需要同目录兼容库，避免包内出现 md5sums 未登记的残留文件。
    for copy in sorted(LAYOUT.rglob(DYLIB_BASENAME)):
        used = False
        for sibling in copy.parent.iterdir():
            if not sibling.is_file() or sibling.name == DYLIB_BASENAME:
                continue
            head = sibling.read_bytes()[:4]
            if head in (b'\xcf\xfa\xed\xfe', b'\xca\xfe\xba\xbe'):
                if (b'@loader_path/' + DYLIB_BASENAME.encode()) in sibling.read_bytes() or \
                   (b'@executable_path/' + DYLIB_BASENAME.encode()) in sibling.read_bytes():
                    used = True
                    break
        if not used:
            copy.unlink()
            rel_copy = copy.relative_to(LAYOUT).as_posix()
            payload = [(r, m) for r, m in payload if r != rel_copy]
            print('清理未引用兼容库:', rel_copy)

    # codesign 重签 App 会生成 _CodeSignature/CodeResources 等文件，这些不在 .stage 清单中；
    # 在生成 md5sums 前补齐，确保包内每个文件都有校验记录。
    known = {rel for rel, _ in payload}
    for path in sorted(LAYOUT.rglob('*')):
        if not path.is_file():
            continue
        rel = path.relative_to(LAYOUT).as_posix()
        if rel.startswith('DEBIAN/') or rel in known:
            continue
        payload.append((rel, path.stat().st_mode & 0o7777))
        known.add(rel)
        print('补登重签产物:', rel)

    installed_size = sum((LAYOUT / rel).stat().st_size for rel, _ in payload) // 1024
    (DEBIAN / 'control').write_text(CONTROL.rstrip('\n') + f'\nInstalled-Size: {installed_size}\n')
    (DEBIAN / 'md5sums').write_text(''.join(
        hashlib.md5((LAYOUT / rel).read_bytes()).hexdigest() + '  ' + rel + '\n'
        for rel, _ in sorted(payload)
    ))
    print(f'已生成 layout/：{len(payload)} 个文件，Installed-Size={installed_size}')
    print('等长替换/更新:', ', '.join(replaced))


if __name__ == '__main__':
    main()
