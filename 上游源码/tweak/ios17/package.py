"""The package for rootless iOS 17.0 to 17.3.1: build/ios17/dev.px86.encore-lite17_<version>_iphoneos-arm64.deb

  package.py --roothide   the same for RootHide: ..._iphoneos-arm64e.deb. As in ../build.py, its files have no /var/jb before them, and
                          its tools take the phone's own files as /rootfs/...
  package.py [17.0 ...]   (only some systems: a package to test, with a version below the real one) after build_compat.py for each of SYSTEMS, which makes the libraries that go into the apps (needs numpy, for ../build.py)

The install hook, the patcher with its decryption helper and libraries, the control app, and a launch daemon that does what the control app
asks for. No hook in SpringBoard and no automatic patching, unlike the package for iOS 16 (../build.py)."""
import hashlib
import plistlib
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))
from build import TIME, archive  # noqa: E402

OUT = ROOT / 'build/ios17'
WORK = OUT / 'package'
SDK = subprocess.check_output(['xcrun', '--sdk', 'iphoneos', '--show-sdk-path'], text=True).strip()
IOS = ['-target', 'arm64-apple-ios16.0', '-isysroot', SDK, '-O2', '-DENCORE_SYSTEM=17']
ROOTHIDE = '--roothide' in sys.argv
CHOSEN = tuple(a for a in sys.argv[1:] if a != '--roothide')
SYSTEMS = CHOSEN or ('17.0', '17.1', '17.2', '17.3')            # encore-patch takes the folder of the phone's version (forSystem in main.mm)
JB = '' if ROOTHIDE else 'var/jb/'
PREFIX = '' if ROOTHIDE else '/var/jb'
SYSTEM = '/rootfs' if ROOTHIDE else ''              # before one of iOS's own files, for the jailbreak's tools
ARCHITECTURE = 'iphoneos-arm64e' if ROOTHIDE else 'iphoneos-arm64'
TWEAKS = 'Library/MobileSubstrate/DynamicLibraries/'
NOT_NEEDED = ('com.apple.private.mobileinstall.allowedSPI',)        # of the control app: it installs nothing here


def run(*command):
    done = subprocess.run([str(c) for c in command], capture_output=True, text=True)
    if done.returncode: sys.exit('%s\n%s' % (' '.join(map(str, command))[:200], done.stderr[-3000:]))


def patcher():
    def compile_(source):
        o = WORK / (source.stem + '.o')
        run('clang++', *IOS, '-std=c++17', '-DENCORE_JAILBREAK=%d' % (2 if ROOTHIDE else 1), '-w', *(['-fobjc-arc'] if source.suffix == '.mm' else []), '-c', source, '-o', o)
        return o
    with ThreadPoolExecutor() as pool:
        objects = list(pool.map(compile_, [ROOT / 'tweak/patcher' / n for n in ('metallib.cpp', 'fixups.cpp', 'rewrite.cpp', 'exports.cpp', 'ipa.cpp', 'main.mm')]))
    out = WORK / 'encore-patch'
    run('clang++', *IOS, *objects, '-framework', 'Foundation', '-lz', '-o', out)
    rights = plistlib.loads((ROOT / 'tweak/patcher/entitlements.plist').read_bytes())
    rights['com.apple.CommCenter.fine-grained'] = ['data-allowed-write']         # encore-patch network
    path = WORK / 'patcher-entitlements.plist'; path.write_bytes(plistlib.dumps(rights))
    run('ldid', '-S%s' % path, out)
    return out


def decrypter():                # scripts/build_decrypt_helper.sh, which links against the stubs of iOS 16, with the SDK's instead
    source = ROOT / 'third_party/ipadecrypt-helper'
    out = WORK / 'decrypt'
    run('clang', *IOS, '-mcpu=apple-a9', '-Wno-deprecated-declarations', '-Wno-unused-function', *sorted(source.glob('*.c')), '-lz', '-o', out)
    run('ldid', '-S%s' % (source / 'entitlements.plist'), out)
    return out


def installer():
    out = WORK / 'EncoreInstaller.dylib'
    run('clang', *IOS, '-arch', 'arm64', '-arch', 'arm64e', '-fobjc-arc', '-Wall', '-Werror', '-dynamiclib', '-install_name', '/' + JB + TWEAKS + out.name,
        ROOT / 'tweak/installer/EncoreInstaller.m', '-framework', 'Foundation', '-o', out)
    run('ldid', '-S', out)
    return out


def app():
    source = ROOT / 'tweak/app'
    out = WORK / 'EncoreLite.app'
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir()
    run('clang', *IOS, '-fobjc-arc', '-Wall', *(source / n for n in ('EncoreLite.m', 'DecryptDay.m', 'Install.m')), '-lz', '-o', out / 'EncoreLite',
        *(x for f in ('UIKit', 'Foundation', 'CoreGraphics', 'UserNotifications', 'WebKit') for x in ('-framework', f)))
    info = plistlib.loads((source / 'Info.plist').read_bytes())
    info.pop('CFBundleURLTypes')                    # a link that starts a download from decrypt.day
    (out / 'Info.plist').write_bytes(plistlib.dumps(info))
    for name in ('AppIcon60x60@2x', 'AppIcon60x60@3x', 'mark@2x', 'mark@3x'): shutil.copy(source / 'icons' / (name + '.png'), out)
    for table in sorted(source.glob('*.lproj/Localizable.strings')):
        (out / table.parent.name).mkdir()
        run('plutil', '-convert', 'binary1', '-o', out / table.parent.name / table.name, table)
    rights = plistlib.loads((source / 'entitlements.plist').read_bytes())
    for name in NOT_NEEDED: rights.pop(name)
    names = 'com.apple.security.exception.mach-lookup.global-name'
    rights[names] = [n for n in rights[names] if n not in ('com.apple.mobile.installd', 'com.apple.lsd.modifydb')]
    # Asking the App Store's daemon for a fresh list of updates.
    rights[names] += ['com.apple.appstored.xpc', 'com.apple.appstored.xpc.updates']
    rights.update({n: True for n in ('com.apple.appstored.private', 'com.apple.appstored.xpc.updates', 'com.apple.itunesstored.private')})
    rights['com.apple.private.appstored'] = ['Update']
    (WORK / 'app.plist').write_bytes(plistlib.dumps(rights))
    run('ldid', '-S%s' % (WORK / 'app.plist'), out / 'EncoreLite')
    return out


def library(path, name):
    out = WORK / name
    out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(path, out)
    subprocess.run(['codesign', '--remove-signature', out], capture_output=True)
    run('ldid', '-S', out)
    return out


def main():
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    with ThreadPoolExecutor() as pool:
        patch, helper, hook, control = (f.result() for f in [pool.submit(f) for f in (patcher, decrypter, installer, app)])
    libraries, texts = {}, {}
    for system in SYSTEMS:
        compat = OUT / 'ref' / system / 'compat'
        for name in ('EncoreApps16.dylib', 'libswift_errno.dylib', 'libswift_stdio.dylib', 'libswift_signal.dylib'):        # the first as the shims look for it
            libraries['usr/lib/encore-lite/%s/%s' % (system, name)] = (library(compat / name.replace('EncoreApps16', 'EncoreApps17'), system + '/' + name), 0o755)
        texts.update({'usr/share/encore-lite/%s/%s' % (system, p.name): (p, 0o644) for p in sorted((compat / 'data').iterdir())})
    # Not into the App Store's own app or TestFlight: what the hook does there is for iOS 16.
    filter_ = WORK / 'EncoreInstaller.plist'; rules = plistlib.loads((ROOT / 'tweak/installer/EncoreInstaller.plist').read_bytes())
    for names in rules['Filter'].values():
        for name in ('com.apple.AppStore', 'AppStore', 'com.apple.TestFlight', 'TestFlight'):
            if isinstance(names, list) and name in names: names.remove(name)
    filter_.write_bytes(plistlib.dumps(rules))
    files = {
        'usr/bin/encore-patch': (patch, 0o755),
        'usr/libexec/encore-lite/decrypt': (helper, 0o755),
        **libraries, **texts,
        TWEAKS + 'EncoreInstaller.dylib': (hook, 0o755),
        TWEAKS + 'EncoreInstaller.plist': (filter_, 0o644),
        **{'Applications/EncoreLite.app/' + str(p.relative_to(control)): (p, 0o755 if p.name == 'EncoreLite' else 0o644) for p in sorted(control.rglob('*')) if p.is_file()},
        'usr/share/doc/encore-lite/LICENSE': (ROOT / 'LICENSE', 0o644),
        'usr/share/doc/encore-lite/THIRD_PARTY_NOTICES.md': (ROOT / 'THIRD_PARTY_NOTICES.md', 0o644),
        'usr/share/doc/encore-lite/ipadecrypt-LICENSE': (ROOT / 'third_party/ipadecrypt-helper/LICENSE', 0o644),
        **{'usr/share/doc/encore-lite/' + p.name: (p, 0o644) for p in sorted((ROOT / 'docs/licenses').iterdir())},
    }
    data = {JB + name: (path.read_bytes(), mode) for name, (path, mode) in files.items()}
    log = PREFIX + '/var/log/encore-patch.log'
    data[JB + 'Library/LaunchDaemons/dev.px86.encore-lite17.requests.plist'] = (plistlib.dumps(dict(
        Label='dev.px86.encore-lite17.requests', ProgramArguments=[PREFIX + '/usr/bin/encore-patch', 'requests'], RunAtLoad=True, UserName='root',
        WatchPaths=[SYSTEM + '/var/containers/Bundle/Application', SYSTEM + '/private/var/tmp/encore-choices'], ProcessType='Interactive', EnablePressuredExit=False,
        StandardOutPath=log, StandardErrorPath=log, EnvironmentVariables={'PATH': '/usr/bin:/bin:/usr/sbin:/sbin'})), 0o644)
    if ROOTHIDE: assert not any(b'/var/jb' in data[n][0] for n in data if n.endswith('.plist')), 'a path of a rootless jailbreak'
    for name, (content, _mode) in data.items(): assert b'/Users/' not in content, 'a path of this computer in ' + name
    fill = lambda name: (HERE / 'package' / name).read_text().replace('@ROOT@', PREFIX).replace('@SYSTEM@', SYSTEM).replace('@ARCHITECTURE@', ARCHITECTURE)
    control_ = fill('control').rstrip('\n') + '\nInstalled-Size: %d\n' % (sum(len(d) for d, _ in data.values()) // 1024)
    meta = {'control': (control_.encode(), 0o644),
            'md5sums': (''.join('%s  %s\n' % (hashlib.md5(d).hexdigest(), n) for n, (d, _) in sorted(data.items())).encode(), 0o644),
            **{n: (fill(n).encode(), 0o755) for n in ('postinst', 'prerm', 'postrm')}}
    if CHOSEN: control_ = re.sub(r'(?m)^(Version: .*)$', r'\1~test%d' % (time.time() // 60), control_)
    meta['control'] = (control_.encode(), 0o644)
    version = next(line[9:] for line in control_.splitlines() if line.startswith('Version: '))
    deb = b'!<arch>\n'
    for name, content in (('debian-binary', b'2.0\n'), ('control.tar.xz', archive(meta)), ('data.tar.xz', archive(data))):
        deb += ('%-16s%-12d%-6d%-6d%-8s%-10d`\n' % (name, TIME, 0, 0, '100644', len(content))).encode() + content + b'\n' * (len(content) % 2)
    out = OUT / ('dev.px86.encore-lite17_%s_%s.deb' % (version, ARCHITECTURE))
    out.write_bytes(deb)
    print('%s: %d files, %.1f MB' % (out, len(data), len(deb) / 1e6))


if __name__ == '__main__':
    main()
