#!/usr/bin/env python3
"""给官方 Encore Lite 0.4.14 的 Mach-O 打 iOS 15 兼容补丁（支持 universal fat）。

要点：
- iOS 16 SDK 编译的二进制使用 LC_DYLD_CHAINED_FIXUPS，dyld4 只按其中的
  dyld_chained_import.lib_ordinal 绑定符号；只改符号表 n_desc 不会生效。
- 因此同时在 chained fixups 导入表与 nlist 中，把 iOS 15 libobjc 不存在的
  ARC ABI 符号改指向随包分发的 libobjc15.dylib。
- 在现有 load command 空隙插入一条 LC_LOAD_DYLIB（不移动任何节数据）。
- LC_BUILD_VERSION.minos/sdk 降到 15.0。
- universal fat（如 EncoreInstaller / EncoreLaunch / EncoreStore）逐 slice
  补丁后重建 fat 头并重排对齐偏移，保证 arm64 与 arm64e 都能加载。
"""
import re
import struct
import sys
from pathlib import Path

LC_SYMTAB = 0x2
LC_LOAD_DYLIB = 0xC
LC_SEGMENT_64 = 0x19
LC_CODE_SIGNATURE = 0x1D
LC_VERSION_MIN_IPHONEOS = 0x25
LC_BUILD_VERSION = 0x32
LC_DYLD_CHAINED_FIXUPS = 0x80000034
DYLIB_CMDS = (0xC, 0x80000018, 0x8000001F, 0x20, 0x80000023)  # LOAD / WEAK / REEXPORT / LAZY / UPWARD
DYLIB_BASENAME = 'libobjc15.dylib'
FAT_MAGIC = 0xCAFEBABE
FAT_CIGAM = 0xBEBAFECA
MH_MAGIC_64 = 0xFEEDFACF

MISSING = {
    '_objc_claimAutoreleasedReturnValue',
    *(f'_objc_retain_x{n}' for n in (1, 2, 3, 4, 8, 9, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28)),
    *(f'_objc_release_x{n}' for n in (1, 8, 9, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28)),
}


def parse_cmds(b):
    magic, cputype, cpusubtype, filetype, ncmds, sizeofcmds, flags, _ = struct.unpack_from('<IiiIIIII', b, 0)
    assert magic == MH_MAGIC_64, '仅支持 64-bit Mach-O'
    assert cputype == 0x0100000C, '仅支持 arm64'
    cmds = []
    off = 32
    for _ in range(ncmds):
        cmd, size = struct.unpack_from('<II', b, off)
        assert size >= 8 and off + size <= 32 + sizeofcmds
        cmds.append((off, cmd, size, bytearray(b[off:off + size])))
        off += size
    assert off == 32 + sizeofcmds, 'load command 区域与 sizeofcmds 不一致'
    return filetype, ncmds, sizeofcmds, flags, cmds


def first_section_offset(cmds):
    return min(
        struct.unpack_from('<I', c, sec_off + 48)[0]
        for _, cmd, _, c in cmds if cmd == LC_SEGMENT_64
        for si in range(struct.unpack_from('<I', c, 64)[0])
        for sec_off in [72 + 80 * si]
        if struct.unpack_from('<I', c, sec_off + 48)[0] > 0
    )


def patch_slice_bytes(data: bytes, label: str = ''):
    """返回 (need, modified, patched_bytes)；返回值与入参等长或仅在 load command 空隙增加 LC_LOAD_DYLIB。"""
    b = bytearray(data)
    filetype, ncmds, sizeofcmds, flags, cmds = parse_cmds(b)
    first_data = first_section_offset(cmds)

    symoff = stroff = nsyms = chain_off = 0
    dylib_cmds = []
    for _, cmd, _, c in cmds:
        if cmd == LC_SYMTAB:
            symoff, nsyms, stroff, _ = struct.unpack_from('<IIII', c, 8)
        elif cmd == LC_DYLD_CHAINED_FIXUPS:
            chain_off = struct.unpack_from('<I', c, 8)[0]
        elif cmd in DYLIB_CMDS:
            dylib_cmds.append(bytes(c))

    def sym_name(strx):
        return b[stroff + strx:b.index(b'\0', stroff + strx)].decode('utf-8', 'replace')

    def cstr_at(off):
        return b[off:b.index(b'\0', off)].decode('utf-8', 'replace')

    def dylib_path(c):
        no = struct.unpack_from('<I', c, 8)[0]
        return c[no:c.index(b'\0', no)].decode('utf-8', 'replace')

    objc_ordinal = next((i + 1 for i, c in enumerate(dylib_cmds)
                         if dylib_path(c).endswith('/libobjc.A.dylib')), None)

    hit_nlist = set()
    for i in range(nsyms):
        pos = symoff + 16 * i
        strx, ntype, nsect, ndesc, _ = struct.unpack_from('<IBBHQ', b, pos)
        if (ntype & 0x0F) == 0x01 and nsect == 0 and sym_name(strx) in MISSING:
            hit_nlist.add(sym_name(strx))

    hit_chain = set()
    if chain_off:
        ver, starts, imports_off, syms_off, count, ifmt, sfmt = struct.unpack_from('<IIIIIII', b, chain_off)
        assert ver == 0 and ifmt == 1 and sfmt == 0, f'{label}: 未知 chained fixups 格式 {ver}/{ifmt}/{sfmt}'
        for i in range(count):
            pos = chain_off + imports_off + 4 * i
            w = struct.unpack_from('<I', b, pos)[0]
            lo, weak, nameoff = w & 0xFF, (w >> 8) & 1, (w >> 9) & 0x7FFFFF
            name = cstr_at(chain_off + syms_off + nameoff)
            if name in MISSING:
                assert lo == objc_ordinal, f'{label}: chain {name} 原 ordinal={lo}，预期 {objc_ordinal}'
                hit_chain.add(name)

    need = hit_nlist | hit_chain
    if need:
        assert objc_ordinal, f'{label}: 找不到 /usr/lib/libobjc.A.dylib 依赖'
    if chain_off:
        assert hit_nlist == need and hit_chain == need, (
            f'{label}: nlist/chained 不一致 {sorted(hit_nlist ^ hit_chain)}')
    assert hit_nlist == need, f'{label}: nlist 命中不全 {sorted(need - hit_nlist)}'

    # 已经打过补丁（例如 libobjc15.dylib 已在依赖中）时只做符号重绑，不重复插入
    dylib_ref = ('@executable_path/' if filetype == 2 else '@loader_path/') + DYLIB_BASENAME
    existing = [i + 1 for i, c in enumerate(dylib_cmds)
                if dylib_path(c) == dylib_ref]
    ordinal = existing[0] if existing else len(dylib_cmds) + 1
    added = 0
    path_bytes = dylib_ref.encode() + b'\0'
    if need and not existing:
        name_field = len(path_bytes) + (-len(path_bytes)) % 8
        added = 24 + name_field
        assert added <= first_data - (32 + sizeofcmds), (
            f'{label}: load command 空隙不足 ({first_data - (32 + sizeofcmds)} < {added})')

    newcmd = bytearray(added)
    if added:
        struct.pack_into('<IIIIII', newcmd, 0, LC_LOAD_DYLIB, added, 24, 2, 0x10000, 0x10000)
        newcmd[24:24 + len(path_bytes)] = path_bytes

    for i in range(nsyms):
        pos = symoff + 16 * i
        strx, ntype, nsect, ndesc, _ = struct.unpack_from('<IBBHQ', b, pos)
        if (ntype & 0x0F) == 0x01 and nsect == 0 and sym_name(strx) in need:
            struct.pack_into('<H', b, pos + 6, (ndesc & 0x00FF) | (ordinal << 8))

    if chain_off:
        ver, starts, imports_off, syms_off, count, ifmt, sfmt = struct.unpack_from('<IIIIIII', b, chain_off)
        for i in range(count):
            pos = chain_off + imports_off + 4 * i
            w = struct.unpack_from('<I', b, pos)[0]
            nameoff = (w >> 9) & 0x7FFFFF
            name = cstr_at(chain_off + syms_off + nameoff)
            if name in need:
                struct.pack_into('<I', b, pos, (w & ~0xFF) | ordinal)

    already15 = all(
        struct.unpack_from('<I', c, 12)[0] <= 0xF0000
        for _, cmd, _, c in cmds if cmd == LC_BUILD_VERSION
    )
    if not need and already15 and not added:
        return False, False, bytes(b)

    kept = []
    for _, cmd, size, c in cmds:
        if cmd == LC_BUILD_VERSION:
            struct.pack_into('<I', c, 12, 0xF0000)  # minos 15.0（sdk 字段不动）
        elif cmd == LC_VERSION_MIN_IPHONEOS:
            struct.pack_into('<I', c, 8, 0xF0000)
        kept.append(c)
    if added:
        kept.append(newcmd)
    total_cmds = sum(len(c) for c in kept)
    assert 32 + total_cmds <= first_data

    p = 32
    for c in kept:
        b[p:p + len(c)] = c
        p += len(c)
    struct.pack_into('<IIII', b, 16, len(kept), total_cmds, flags, 0)
    return bool(need), True, bytes(b)


def patch(path: Path, plist: Path | None = None):
    data = path.read_bytes()
    magic = struct.unpack_from('>I', data, 0)[0]
    all_need = False
    all_modified = False
    if magic in (FAT_MAGIC, FAT_CIGAM):
        nfat = struct.unpack_from('>I', data, 4)[0]
        slices = []
        for i in range(nfat):
            cputype, cpusubtype, offset, size, align = struct.unpack_from('>IIIII', data, 8 + 20 * i)
            need, modified, patched = patch_slice_bytes(
                data[offset:offset + size], f'{path.name}:slice{i}')
            all_need |= need
            all_modified |= modified
            slices.append((cputype, cpusubtype, patched, align))
        hdr = bytearray(struct.pack('>II', FAT_MAGIC, nfat))
        body = bytearray()
        cur = 8 + 20 * nfat
        for cputype, cpusubtype, patched, align in slices:
            a = 1 << align
            pad = (-cur) % a
            body.extend(b'\0' * pad)
            cur += pad
            hdr.extend(struct.pack('>IIIII', cputype, cpusubtype, cur, len(patched), align))
            body.extend(patched)
            cur += len(patched)
        out = bytes(hdr) + bytes(body)
    elif struct.unpack_from('<I', data, 0)[0] == MH_MAGIC_64:
        all_need, all_modified, out = patch_slice_bytes(data, path.name)
    else:
        return False, False

    if all_modified:
        path.write_bytes(out)
        if plist:
            text = plist.read_text()
            text, n = re.subn(r'(<key>MinimumOSVersion</key>\s*<string>)16\.0(</string>)', r'\g<1>15.0\g<2>', text)
            assert n == 1
            plist.write_text(text)
        print(f'patched {path.name} [{"fat" if magic in (FAT_MAGIC, FAT_CIGAM) else "thin"}]: '
              f'ARC={bool(all_need)}, minos 15.0')
    return all_need, all_modified


if __name__ == '__main__':
    patch(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None)
