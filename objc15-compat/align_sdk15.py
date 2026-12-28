#!/usr/bin/env python3
"""把包内所有 Mach-O（含 universal fat 的每个 slice）的 LC_BUILD_VERSION
platform/minos/sdk 全部对齐到 iOS 15.0，避免 iOS 15 的 dyld/libobjc/UIKit 按
Mac Catalyst 或 iOS 16+ SDK 二进制处理。原地 4 字节改写，不改 Mach-O 布局。
"""
import struct
import sys
from pathlib import Path

LC_BUILD_VERSION = 0x32
LC_VERSION_MIN_IPHONEOS = 0x25
IOS15 = 0xF0000  # 15.0 << 16
PLATFORM_IOS = 2  # 上游以 -target ...-macabi 编译，必须归一化回 PLATFORM_IOS


def patch_slice(b: bytearray, base: int = 0) -> int:
    magic, cputype, cpusubtype, filetype, ncmds, sizeofcmds, flags, _ = struct.unpack_from('<IiiIIIII', b, base)
    assert magic == 0xFEEDFACF or magic == 0xCEFAEDFE, f'仅支持 64-bit Mach-O @ {base}'
    if magic == 0xCEFAEDFE:  # 大端 64-bit（fat 中罕见）
        raise ValueError('big-endian Mach-O not supported')
    off = base + 32
    changed = 0
    for _ in range(ncmds):
        cmd, size = struct.unpack_from('<II', b, off)
        if cmd == LC_BUILD_VERSION:
            if struct.unpack_from('<I', b, off + 8)[0] != PLATFORM_IOS:
                struct.pack_into('<I', b, off + 8, PLATFORM_IOS)
                changed += 1
            for field_off in (12, 16):  # minos, sdk
                if struct.unpack_from('<I', b, off + field_off)[0] != IOS15:
                    struct.pack_into('<I', b, off + field_off, IOS15)
                    changed += 1
        elif cmd == LC_VERSION_MIN_IPHONEOS:
            if struct.unpack_from('<I', b, off + 8)[0] != IOS15:
                struct.pack_into('<I', b, off + 8, IOS15)
                changed += 1
        off += size
    return changed


def patch_file(path: Path) -> int:
    b = bytearray(path.read_bytes())
    magic = struct.unpack_from('<I', b, 0)[0]
    changed = 0
    if magic in (0xCAFEBABE, 0xBEBAFECA):  # FAT_MAGIC / FAT_CIGAM (32-bit fat header)
        nfat = struct.unpack_from('>I', b, 4)[0]
        for i in range(nfat):
            cputype, cpusubtype, offset, size, align = struct.unpack_from('>IIIII', b, 8 + 20 * i)
            smagic = struct.unpack_from('<I', b, offset)[0]
            if smagic == 0xFEEDFACF:
                changed += patch_slice(b, offset)
    elif magic == 0xFEEDFACF:
        changed = patch_slice(b, 0)
    else:
        return 0
    if changed:
        path.write_bytes(b)
    return changed


if __name__ == '__main__':
    for arg in sys.argv[1:]:
        p = Path(arg)
        print(f'{p.name}: {patch_file(p)} fields -> 15.0')
