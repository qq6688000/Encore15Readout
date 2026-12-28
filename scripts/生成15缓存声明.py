#!/usr/bin/env python3
"""从经过 IPSW 身份核验的 iOS 15.5 cache 生成独立链接声明；不生成运行时兼容实现。"""
from pathlib import Path
import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {'productVersion': '15.5', 'buildVersion': '19F77', 'productType': 'iPhone14,3', 'chip': 'A15'}


def sha256(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(4 * 1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def wanted(path):
    if path.startswith('/usr/lib/swift/'):
        return True
    parts = path.split('/')
    return path.startswith(('/System/Library/Frameworks/', '/System/Library/PrivateFrameworks/')) and len(parts) >= 3 and parts[-2] == parts[-1] + '.framework'


def exports(cache, path, seen=None):
    seen = seen if seen is not None else set()
    if path in seen or path not in cache.by_path:
        return set()
    seen.add(path)
    image = cache.by_path[path].parse()
    result = set(image.exports())
    for kind, dependency in image.deps:
        if kind == 'reexport':
            result |= exports(cache, dependency, seen)
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--cache', type=Path, required=True, help='iOS 15.5 IPSW 解出的 dyld_shared_cache_arm64e 主文件')
    ap.add_argument('--身份', type=Path, required=True, help='由 IPSW Restore.plist 与型号核验生成的 JSON 身份记录')
    ap.add_argument('--out', type=Path, required=True, help='新的空输出目录；禁止覆盖既有目录')
    args = ap.parse_args()
    if not args.cache.is_file():
        ap.error(f'cache 主文件不存在：{args.cache}')
    if not args.身份.is_file():
        ap.error(f'身份记录不存在：{args.身份}')
    if args.out.exists() and any(args.out.iterdir()):
        ap.error(f'拒绝覆盖非空输出目录：{args.out}')
    identity = json.loads(args.身份.read_text())
    for key, expected in EXPECTED.items():
        actual = str(identity.get(key, ''))
        if actual != expected:
            ap.error(f'IPS W/目标身份不匹配：{key}={actual!r}，要求 {expected!r}')
    cache_hash = sha256(args.cache)
    if identity.get('cacheSha256') != cache_hash:
        ap.error('身份记录中的 cacheSha256 与实际 cache 不一致')
    with args.cache.open('rb') as f:
        magic = f.read(16).split(b'\0', 1)[0].decode('ascii', 'replace')
    if 'arm64e' not in magic:
        ap.error(f'必须是 arm64e cache，读取到 magic={magic!r}')
    sys.path.insert(0, str(ROOT / 'scripts/modern/relink27'))
    try:
        import dsc
        cache = dsc.Cache(str(args.cache))
        if not cache.images:
            raise ValueError('没有可解析映像')
    except Exception as exc:
        ap.error(f'当前 cache 解析器无法读取目标格式；不能拿 iOS 16 cache 冒充：{type(exc).__name__}: {exc}')
    rows = []
    for install_name in sorted(cache.by_path):
        if not wanted(install_name):
            continue
        symbols = sorted(exports(cache, install_name))
        if symbols:
            rows.append((install_name, symbols))
    collisions = {}
    for name, _symbols in rows:
        collisions.setdefault(name.rsplit('/', 1)[-1], []).append(name)
    args.out.mkdir(parents=True, exist_ok=True)
    pathdir = args.out / '按安装路径'
    pathdir.mkdir(parents=True, exist_ok=True)
    for name, symbols in rows:
        leaf = name.rsplit('/', 1)[-1] + '.tbd'
        body = ("--- !tapi-tbd\ntbd-version: 4\ntargets: [ arm64-ios ]\n" +
                f"install-name: '{name}'\nexports:\n  - targets: [ arm64-ios ]\n    symbols: [ " +
                ', '.join("'%s'" % n.replace("'", "''") for n in symbols) + " ]\n...\n")
        full = pathdir / (name.lstrip('/') + '.tbd')
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(body)
        if len(collisions[leaf[:-4]]) == 1:
            (args.out / leaf).write_text(body)
    manifest = {
        'purpose': 'linker export declarations only; not an iOS 15 compatibility library',
        'identity': identity,
        'cachePath': str(args.cache), 'cacheSha256': cache_hash, 'cacheMagic': magic,
        'imageCount': len(cache.images), 'libraryCount': len(rows),
        'exports': {name: len(symbols) for name, symbols in rows},
        'limitations': ['IPS W provenance is recorded but cannot be cryptographically established from an extracted cache alone.',
                        'No ABI, behavior, RootHide injection, application or package validation is performed.'],
    }
    (args.out / '身份与导出清单.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    print(f'已生成 {len(rows)} 个链接声明。它们不证明兼容，不可直接当作完整移植产物。cache SHA-256={cache_hash}')


if __name__ == '__main__':
    main()
