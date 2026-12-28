#!/usr/bin/env python3
"""静态比较 iOS 15.5 与 iOS 16 dyld cache 的库/导出差异，不触碰设备。"""
from pathlib import Path
import argparse
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[1]


def image_exports(cache, path, seen=None):
    seen = seen if seen is not None else set()
    if path in seen or path not in cache.by_path:
        return set()
    seen.add(path)
    image = cache.by_path[path].parse()
    result = set(image.exports())
    for kind, dependency in image.deps:
        if kind == 'reexport':
            result |= image_exports(cache, dependency, seen)
    return result


def relevant(path):
    if path.startswith('/usr/lib/swift/'):
        return True
    parts = path.split('/')
    return path.startswith(('/System/Library/Frameworks/', '/System/Library/PrivateFrameworks/')) and len(parts) >= 3 and parts[-2] == parts[-1] + '.framework'


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def load(path):
    if not path.is_file():
        raise SystemExit(f'cache 主文件不存在：{path}')
    with path.open('rb') as stream:
        magic = stream.read(16).split(b'\0', 1)[0].decode('ascii', 'replace')
    if 'arm64e' not in magic:
        raise SystemExit(f'预期 arm64e dyld cache，实际 magic={magic!r}；拒绝伪装目标架构')
    sys.path.insert(0, str(ROOT / 'scripts/modern/relink27'))
    import dsc
    try:
        cache = dsc.Cache(str(path))
    except Exception as exc:
        raise SystemExit(f'无法读取 cache（可能是较旧格式或缺子缓存）：{exc}')
    if not cache.images:
        raise SystemExit('cache 没有可解析映像')
    libs = {p: image_exports(cache, p) for p in sorted(cache.by_path) if relevant(p)}
    return cache, libs, magic


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--ios15-cache', type=Path, required=True, help='来自 iOS 15.5 / 19F77 IPSW 的 arm64e 主 cache')
    ap.add_argument('--ios16-cache', type=Path, required=True, help='上游 iOS 16 基线 arm64 主 cache')
    ap.add_argument('--out', type=Path, required=True, help='输出目录（由本脚本创建）')
    args = ap.parse_args()
    c15, e15, m15 = load(args.ios15_cache)
    c16, e16, m16 = load(args.ios16_cache)
    paths = sorted(set(e15) | set(e16))
    rows = []
    for path in paths:
        a, b = e15.get(path, set()), e16.get(path, set())
        if path not in e15 or path not in e16 or a != b:
            rows.append({'install_name': path, 'present_ios15': path in e15, 'present_ios16': path in e16,
                         'only_ios15': sorted(a - b), 'only_ios16': sorted(b - a)})
    args.out.mkdir(parents=True, exist_ok=True)
    report = {
        'scope': 'static export comparison only; not a compatibility claim',
        'target_asserted_by_operator': {'product_version': '15.5', 'build': '19F77', 'device': 'iPhone14,3', 'chip': 'A15', 'jailbreak': 'RootHide'},
        'ios15_cache': {'path': str(args.ios15_cache), 'sha256': digest(args.ios15_cache), 'magic': m15, 'images': len(c15.images), 'libraries': len(e15)},
        'ios16_reference_cache': {'path': str(args.ios16_cache), 'sha256': digest(args.ios16_cache), 'magic': m16, 'images': len(c16.images), 'libraries': len(e16)},
        'changed_library_count': len(rows), 'changes': rows,
        'warning': 'cache 文件本身不能证明来自 19F77；须随报告保留 IPSW BuildManifest 来源及 cache 提取记录。缺少设备实测不等于运行通过。',
    }
    dest = args.out / '缓存差异.json'
    dest.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(f'已写 {dest}：差异库 {len(rows)} 个；15.5 cache SHA-256 {report["ios15_cache"]["sha256"]}')


if __name__ == '__main__':
    main()
