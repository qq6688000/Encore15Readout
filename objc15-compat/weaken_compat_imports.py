#!/usr/bin/env python3
"""Mark every EncoreApps15.dylib undefined symbol absent from iOS 15.5 as N_WEAK_REF.

EncoreApps15.dylib is built against an iOS 16+ SDK.  Its CloudKit/Foundation/AppIntents
Swift symbols that iOS 15 does not export are strong imports, so dyld aborts the
moment any adapted app loads it (e.g. _$sSo10CKDatabaseC8CloudKitE14DatabaseChangeO12ModificationVMn).
Weakening those imports lets dyld bind them to NULL instead of terminating the process.
"""
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CATALOG = HERE / 'ios15-cache-symbols.tsv'
LC_SYMTAB = 0x2
N_WEAK_REF = 0x0040
N_TYPE = 0x0E
N_UNDF = 0x00


def patch(path: Path, available: set[str]) -> int:
    data = bytearray(path.read_bytes())
    if data[:4] != b'\xcf\xfa\xed\xfe':
        raise SystemExit(f'not a thin arm64 Mach-O: {path}')
    ncmds = struct.unpack_from('<I', data, 16)[0]
    cmd = 32
    symtab = None
    for _ in range(ncmds):
        c, sz = struct.unpack_from('<II', data, cmd)
        if c == LC_SYMTAB:
            symtab = struct.unpack_from('<IIII', data, cmd + 8)
            break
        cmd += sz
    if symtab is None:
        raise SystemExit(f'no LC_SYMTAB: {path}')
    symoff, nsyms, stroff, strsize = symtab
    patched = 0
    for i in range(nsyms):
        at = symoff + i * 16
        n_strx, n_type, n_sect, n_desc, n_value = struct.unpack_from('<IBBHQ', data, at)
        if (n_type & N_TYPE) != N_UNDF or n_strx >= strsize:
            continue
        end = data.find(b'\0', stroff + n_strx)
        if end < 0:
            continue
        name = data[stroff + n_strx:end].decode('utf-8', 'replace')
        if name and name not in available and not (n_desc & N_WEAK_REF):
            struct.pack_into('<H', data, at + 6, n_desc | N_WEAK_REF)
            patched += 1
    if patched:
        path.write_bytes(data)
    return patched


def main():
    if not CATALOG.is_file():
        sys.exit(f'缺少 iOS 15 符号目录: {CATALOG}，请先运行 build_ios15_cache_catalog.py')
    available = set()
    for line in CATALOG.read_text().splitlines():
        if '\t' in line:
            available.add(line.split('\t', 1)[1])
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / 'layout/usr/lib/encore-lite/EncoreApps15.dylib'
    n = patch(target, available)
    print(f'{target.name}: 弱化 {n} 个 iOS 15 缺失导入')


if __name__ == '__main__':
    main()
