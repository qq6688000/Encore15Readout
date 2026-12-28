#!/usr/bin/env python3
"""把 EncoreApps15.dylib 中 iOS 15 不存在的两个 SwiftUI 自动链接强依赖改成弱依赖。

/usr/lib/swift/Charts 与 /usr/lib/swift/_PhotosUI_SwiftUI 是 iOS 16 引入的，
而 EncoreApps15.dylib 的未定义符号表中没有任何符号来自这两个库（已对照
iOS 15.5 dyld shared cache 全量 1,387,216 个导出符号核验），所以改为
LC_LOAD_WEAK_DYLIB 后 iOS 15 dyld 不会因它们缺失而中止进程。
"""
import struct
import sys
from pathlib import Path

LC_LOAD_DYLIB = 0xC
LC_LOAD_WEAK_DYLIB = 0x80000018
WEAKEN = {'/usr/lib/swift/Charts', '/usr/lib/swift/_PhotosUI_SwiftUI'}


def patch(path: Path):
    b = bytearray(path.read_bytes())
    assert struct.unpack_from('<I', b, 0)[0] == 0xFEEDFACF, '仅支持 thin 64-bit Mach-O'
    ncmds, sizeofcmds = struct.unpack_from('<II', b, 16)
    off = 32
    changed = []
    for _ in range(ncmds):
        cmd, size = struct.unpack_from('<II', b, off)
        if cmd == LC_LOAD_DYLIB:
            no = struct.unpack_from('<I', b, off + 8)[0]
            name = b[off + no:b.index(b'\0', off + no)].decode()
            if name in WEAKEN:
                struct.pack_into('<I', b, off, LC_LOAD_WEAK_DYLIB)
                changed.append(name)
        off += size
    assert off == 32 + sizeofcmds
    if changed:
        path.write_bytes(b)
    return changed


if __name__ == '__main__':
    for arg in sys.argv[1:]:
        print(arg, patch(Path(arg)))
