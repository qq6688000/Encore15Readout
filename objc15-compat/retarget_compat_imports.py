#!/usr/bin/env python3
"""Retarget EncoreApps15.dylib imports to the real iOS 15.5 shared-cache providers.

On iOS 16 Apple moved many Swift symbols from /usr/lib/swift/libswift*.dylib into
the parent frameworks.  EncoreApps15.dylib was linked against that layout, so on
iOS 15 dyld aborts on the first strong symbol that moved, e.g.

  _$sSo10CKDatabaseC8CloudKitE14DatabaseChangeO12ModificationVMn
    referenced from CloudKit.framework/CloudKit
    actually provided by /usr/lib/swift/libswiftCloudKit.dylib

This script rewrites the classic bind/weak_bind/lazy_bind opcode ordinals and
nlist library ordinals to the actual iOS 15 providers, adding a few LC_LOAD_DYLIB
commands in the __TEXT header padding, and marks genuinely absent symbols as
weak imports so dyld never aborts at launch.
"""
import struct
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
CATALOG = HERE / 'ios15-cache-symbols.tsv'
LC_REQ_DYLD = 0x80000000
LC_LOAD_DYLIB = 0xC
LC_LOAD_WEAK_DYLIB = 0x18 | LC_REQ_DYLD
LC_REEXPORT_DYLIB = 0x1F | LC_REQ_DYLD
LC_DYLD_INFO_ONLY = 0x22 | LC_REQ_DYLD
LC_SYMTAB = 0x2
N_WEAK_REF = 0x0040
BIND_SYMBOL_FLAGS_WEAK_IMPORT = 0x1

# Providers worth adding to the header padding, in priority order.
PREFERRED = [
    '/usr/lib/swift/libswiftCloudKit.dylib',
    '/usr/lib/swift/libswiftFoundation.dylib',
    '/System/Library/PrivateFrameworks/UIKitCore.framework/UIKitCore',
    '/usr/lib/system/libsystem_c.dylib',
    '/usr/lib/system/libsystem_kernel.dylib',
    '/usr/lib/system/libsystem_malloc.dylib',
    '/usr/lib/system/libdispatch.dylib',
    '/usr/lib/system/libdyld.dylib',
    '/usr/lib/system/libsystem_m.dylib',
    '/usr/lib/system/libsystem_pthread.dylib',
    '/usr/lib/swift/libswiftCoreGraphics.dylib',
]


def uleb(d, i):
    v = sh = 0
    while True:
        x = d[i]
        i += 1
        v |= (x & 0x7F) << sh
        sh += 7
        if not (x & 0x80):
            return v, i


def sleb(d, i):
    v = sh = 0
    while True:
        x = d[i]
        i += 1
        v |= (x & 0x7F) << sh
        sh += 7
        if not (x & 0x80):
            if x & 0x40:
                v -= 1 << sh
            return v, i


def load_catalog():
    prov = defaultdict(set)
    bylib = defaultdict(set)
    for line in CATALOG.read_text().splitlines():
        if '\t' not in line:
            continue
        path, sym = line.split('\t', 1)
        prov[sym].add(path)
        bylib[path].add(sym)
    return prov, bylib


def load_commands(d):
    ncmds, sizeofcmds = struct.unpack_from('<II', d, 16)
    cmds = []
    c = 32
    for _ in range(ncmds):
        cmd, sz = struct.unpack_from('<II', d, c)
        cmds.append((c, cmd, sz))
        c += sz
    return cmds, c


def dylib_path(d, at):
    off = struct.unpack_from('<I', d, at + 8)[0]
    return d[at + off:d.find(b'\0', at + off)].decode('utf-8', 'replace')


def make_dylib_cmd(path, cmd=LC_LOAD_DYLIB):
    name = path.encode() + b'\0'
    size = (24 + len(name) + 7) & ~7
    buf = bytearray(size)
    struct.pack_into('<IIIIIII', buf, 0, cmd, size, 24, 2, 0x00010000, 0x00010000, 0)
    buf[24:24 + len(name)] = name
    return bytes(buf)


def choose_provider(sym, lib, prov, bylib, ordinal_by_path):
    """Return (ordinal, path) of a valid iOS 15 provider for `sym`, or None."""
    # Provider presence and load-command availability are separate: the desired
    # iOS 15 provider may be known in cache but absent from the current dylib list.
    if sym in bylib.get(lib, ()) and lib in ordinal_by_path:
        return ordinal_by_path[lib], lib
    candidates = prov.get(sym)
    if not candidates:
        return None
    leaf = lib.rsplit('/', 1)[-1]
    ordered = sorted(candidates, key=lambda p: (
        0 if p.endswith('/libswift' + leaf + '.dylib') and p in ordinal_by_path else
        1 if p in ordinal_by_path and '/usr/lib/swift/libswift' in p else
        2 if p in ordinal_by_path else
        3 if p.endswith('/libswift' + leaf + '.dylib') else 4, p))
    for p in ordered:
        if p in ordinal_by_path:
            return ordinal_by_path[p], p
    return None


def uleb_encode(v):
    out = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        out.append(b | (0x80 if v else 0))
        if not v:
            return bytes(out)


def patch_bind_stream(d, start, size, prov, bylib, ordinal_by_path, dylibs, stats):
    """Emit a rewritten classic dyld bind opcode stream with real iOS 15 ordinals."""
    i, end = start, start + size
    out = bytearray()
    sym = ''
    ordv = 0
    while i < end:
        at = i
        b = d[i]
        op = b & 0xF0
        imm = b & 0x0F
        i += 1
        if op == 0x00:  # DONE
            out.append(b)
        elif op == 0x10:  # SET_DYLIB_ORDINAL_IMM
            ordv = imm
            out.append(b)
        elif op == 0x20:  # SET_DYLIB_ORDINAL_ULEB
            ordv, i = uleb(d, i)
            out.append(b)
            out.extend(d[at + 1:i])
        elif op == 0x30:  # SET_DYLIB_SPECIAL_IMM
            ordv = ((ordv & 0xF0) | imm) if imm else 0
            out.append(b)
        elif op == 0x40:  # SET_SYMBOL_TRAILING_FLAGS_IMM
            e = d.find(b'\0', i)
            if e < 0 or e >= end:
                break
            sym = d[i:e].decode('utf-8', 'replace')
            name_bytes = d[i:e + 1]
            i = e + 1
            if sym:
                lib = dylibs[ordv - 1] if 1 <= ordv <= len(dylibs) else ''
                hit = choose_provider(sym, lib, prov, bylib, ordinal_by_path)
                if hit is not None:
                    new_ord, _ = hit
                    if new_ord != ordv:
                        out.append(0x20)  # SET_DYLIB_ORDINAL_ULEB (any ordinal)
                        out.extend(uleb_encode(new_ord))
                        ordv = new_ord
                        stats['redirected'] += 1
                    out.append(0x40 | imm)
                else:
                    if not (imm & BIND_SYMBOL_FLAGS_WEAK_IMPORT):
                        stats['weakened'] += 1
                    out.append(0x40 | imm | BIND_SYMBOL_FLAGS_WEAK_IMPORT)
                out.extend(name_bytes)
            else:
                out.append(b)
                out.extend(name_bytes)
        elif op == 0x60:
            _, i = sleb(d, i)
            out.extend(d[at:i])
        elif op in (0x70, 0x80):
            _, i = uleb(d, i)
            out.extend(d[at:i])
        elif op == 0xC0:
            _, i = uleb(d, i)
            _, i = uleb(d, i)
            out.extend(d[at:i])
        else:
            out.append(b)
    return bytes(out)


def main():
    if not CATALOG.is_file():
        sys.exit(f'缺少目录: {CATALOG}')
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / 'layout/usr/lib/encore-lite/EncoreApps15.dylib'
    prov, bylib = load_catalog()
    d = bytearray(target.read_bytes())
    if d[:4] != b'\xcf\xfa\xed\xfe':
        sys.exit('不是 thin arm64 Mach-O')
    cmds, end_cmds = load_commands(d)

    dylibs = []
    info = None
    symtab = None
    for at, cmd, sz in cmds:
        if cmd in (LC_LOAD_DYLIB, LC_LOAD_WEAK_DYLIB, LC_REEXPORT_DYLIB):
            dylibs.append(dylib_path(d, at))
        elif cmd == LC_DYLD_INFO_ONLY:
            info = struct.unpack_from('<IIIIIIIIII', d, at + 8)
        elif cmd == LC_SYMTAB:
            symtab = struct.unpack_from('<IIII', d, at + 8)
    if info is None or symtab is None:
        sys.exit('缺少 LC_DYLD_INFO_ONLY 或 LC_SYMTAB')

    # Find the header padding between the end of load commands and the first section.
    first_data = len(d)
    for at, cmd, sz in cmds:
        if cmd == 0x19:
            nsects = struct.unpack_from('<I', d, at + 64)[0]
            for j in range(nsects):
                off = struct.unpack_from('<I', d, at + 72 + j * 80 + 48)[0]
                if off:
                    first_data = min(first_data, off)
    gap = first_data - end_cmds
    print(f'header padding: {gap} bytes, existing dylibs: {len(dylibs)}')

    # Determine which new providers are actually needed by at least one import.
    needed = defaultdict(int)
    symoff, nsyms, stroff, strsize = symtab
    for i in range(nsyms):
        sx, ty, sec, desc, val = struct.unpack_from('<IBBHQ', d, symoff + i * 16)
        if (ty & 0x0E) != 0 or sx >= strsize:
            continue
        e = d.find(b'\0', stroff + sx)
        if e < 0:
            continue
        sym = d[stroff + sx:e].decode('utf-8', 'replace')
        ordv = (desc >> 8) & 0xFF
        lib = dylibs[ordv - 1] if 1 <= ordv <= len(dylibs) else ''
        if not sym or sym in bylib.get(lib, ()):
            continue
        ps = prov.get(sym)
        if not ps:
            continue
        for p in PREFERRED:
            if p not in dylibs and p in ps:
                needed[p] += 1
                break

    # Drop the old LC_CODE_SIGNATURE command: codesign will append a fresh one.
    sig_cmd = next((at for at, cmd, sz in cmds if cmd == 0x1D), None)
    added = []
    old_sig_cmd_at = next((at for at, cmd, sz in cmds if cmd == 0x1D), None)
    old_sig_off = struct.unpack_from('<I', d, old_sig_cmd_at + 8)[0] if old_sig_cmd_at is not None else 0

    # Overwrite the trailing LC_CODE_SIGNATURE command (last command) with new dylibs.
    pos = end_cmds - 16 if sig_cmd is not None else end_cmds
    for p in PREFERRED:
        if p not in dylibs and p in needed:
            cmd = make_dylib_cmd(p)
            if pos + len(cmd) + 16 > first_data:  # leave room for codesign's new command
                continue
            d[pos:pos + len(cmd)] = cmd
            pos += len(cmd)
            dylibs.append(p)
            added.append(p)
    if added:
        ncmds = struct.unpack_from('<I', d, 16)[0]
        struct.pack_into('<II', d, 16, ncmds - 1 + len(added), pos - 32)
        print('added dylibs:', ', '.join(added))
    ordinal_by_path = {p: i + 1 for i, p in enumerate(dylibs)}

    # Redirect / weaken nlist ordinals.
    stats = {'redirected': 0, 'weakened': 0}
    for i in range(nsyms):
        at = symoff + i * 16
        sx, ty, sec, desc, val = struct.unpack_from('<IBBHQ', d, at)
        if (ty & 0x0E) != 0 or sx >= strsize:
            continue
        e = d.find(b'\0', stroff + sx)
        if e < 0:
            continue
        sym = d[stroff + sx:e].decode('utf-8', 'replace')
        ordv = (desc >> 8) & 0xFF
        lib = dylibs[ordv - 1] if 1 <= ordv <= len(dylibs) else ''
        hit = choose_provider(sym, lib, prov, bylib, ordinal_by_path)
        if hit is not None:
            new_ord, _ = hit
            if new_ord != ordv:
                desc = ((desc & 0x00FF) | (new_ord << 8)) & 0xFFFF
                struct.pack_into('<H', d, at + 6, desc)
                stats['redirected'] += 1
        else:
            if not (desc & N_WEAK_REF):
                struct.pack_into('<H', d, at + 6, desc | N_WEAK_REF)
                stats['weakened'] += 1

    # Redirect / weaken bind opcode ordinals (dyld uses these for non-lazy binds).
    # Emit the rewritten streams after the existing file (dropping the old code
    # signature) and update LC_DYLD_INFO_ONLY to point at them.
    ro, rs, bo, bs, wbo, wbs, lbo, lbs, eo, es = info
    streams = []
    for start, size in ((bo, bs), (wbo, wbs), (lbo, lbs)):
        streams.append(patch_bind_stream(d, start, size, prov, bylib, ordinal_by_path, dylibs, stats) if size else b'')

    # Drop the old signature blob; codesign will append a fresh one.
    if old_sig_off:
        del d[old_sig_off:]
    cmds2, _ = load_commands(d)
    link_at = next(at for at, cmd, sz in cmds2 if cmd == 0x19 and d[at + 8:at + 24] == b'__LINKEDIT' + b'\0' * 6)
    link_fileoff, link_filesize = struct.unpack_from('<QQ', d, link_at + 40)
    link_vmsize = struct.unpack_from('<Q', d, link_at + 32)[0]
    info_at = next(at for at, cmd, sz in cmds2 if cmd == LC_DYLD_INFO_ONLY)
    new_offsets = []
    pos = (len(d) + 7) & ~7
    for stream in streams:
        d.extend(b'\0' * (pos - len(d)))
        new_offsets.append((pos, len(stream)))
        d.extend(stream)
        pos = (len(d) + 7) & ~7
    # Reserve room for the new code signature appended by codesign, and extend __LINKEDIT.
    reserve = 256 * 1024
    d.extend(b'\0' * reserve)
    # __LINKEDIT must cover every dyld info stream and the new code signature.
    new_link_size = len(d) - link_fileoff
    struct.pack_into('<Q', d, link_at + 32, (new_link_size + 4095) & ~4095)
    struct.pack_into('<Q', d, link_at + 48, new_link_size)
    struct.pack_into('<IIIIIIIIII', d, info_at + 8,
                     ro, rs, new_offsets[0][0], new_offsets[0][1],
                     new_offsets[1][0], new_offsets[1][1],
                     new_offsets[2][0], new_offsets[2][1], eo, es)
    target.write_bytes(d)
    print(f"redirected {stats['redirected']} imports, weakened {stats['weakened']}")


if __name__ == '__main__':
    main()
