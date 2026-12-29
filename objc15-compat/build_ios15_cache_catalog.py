#!/usr/bin/env python3
"""Extract the real iOS 15.5 exported-symbol catalog from dyld_shared_cache_arm64e(.1).

The official Encore Lite 0.4.14 binaries assume an iOS 16 system.  This catalog
lets us verify our iOS 15 compat dylib (and any injected binary) against the
exact symbols the target OS exports, instead of guessing one symbol at a time.
"""
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE_DIR = HERE.parent / 'ios15-cache'
OUT = HERE / 'ios15-cache-symbols.tsv'

LC_SEGMENT_64 = 0x19
LC_DYLD_EXPORTS_TRIE = 0x80000033
LC_SYMTAB = 0x2
LC_REEXPORT_DYLIB = 0x8000001F


def uleb(buf, pos):
    end = len(buf)
    v = 0
    shift = 0
    p = pos
    while p < end:
        b = buf[p]
        p += 1
        if shift < 64:
            v |= (b & 0x7F) << shift
        shift += 7
        if not (b & 0x80):
            break
    return v, p


def trie_symbols(trie):
    """Walk a dyld export trie and yield every terminal symbol name."""
    end = len(trie)
    out = []

    def walk(pos, prefix):
        if pos >= end:
            return
        size, p = uleb(trie, pos)
        if size:
            # Terminal node: flags, ordinal, address follow; the symbol is complete.
            out.append(prefix)
            p += size
        if p >= end:
            return
        n = trie[p]
        p += 1
        for _ in range(n):
            q = p
            while q < end and trie[q]:
                q += 1
            if q >= end:
                return
            edge = trie[p:q].decode('utf-8', 'replace')
            p = q + 1
            child, p = uleb(trie, p)
            walk(child, prefix + edge)

    walk(0, '')
    return out


def load_caches():
    """Return (images, caches); both subcaches list all images in imagesText."""
    caches = []
    images = None
    for fn in ('dyld_shared_cache_arm64e', 'dyld_shared_cache_arm64e.1'):
        path = CACHE_DIR / fn
        if not path.is_file():
            continue
        data = path.read_bytes()
        mo, mc, io, ic = struct.unpack_from('<IIII', data, 16)
        mappings = []
        for i in range(mc):
            a, s, fo, mp, ip = struct.unpack_from('<QQQII', data, mo + i * 32)
            mappings.append((a, a + s, fo))
        itoff, itcnt = struct.unpack_from('<QQ', data, 0x88)
        if images is None:
            with path.open('rb') as f:
                f.seek(itoff)
                blob = f.read(itcnt * 32)
            images = []
            for i in range(itcnt):
                entry = blob[i * 32:(i + 1) * 32]
                load_addr = struct.unpack_from('<Q', entry, 16)[0]
                path_off = struct.unpack_from('<I', entry, 28)[0]
                images.append((load_addr, path_off))
        caches.append((mappings, data))
    return images, caches


def vaddr_to_offset(mappings, addr):
    for lo, hi, off in mappings:
        if lo <= addr < hi:
            return off + (addr - lo)
    return None


def global_vaddr_to_offset(caches, addr):
    """Shared __LINKEDIT lives in the last subcache, so translate across all caches."""
    for mappings, data in caches:
        off = vaddr_to_offset(mappings, addr)
        if off is not None:
            return data, off
    return None, None


def main():
    images, caches = load_caches()
    if not caches or not images:
        sys.exit('未找到 iOS 15 dyld shared cache')
    # imagesText came from the first (main) cache, so pathOff indexes its string pool.
    path_data = caches[0][1]
    results = {}
    for load_addr, path_off in images:
        # Find the subcache that holds this image.
        chosen = None
        for mappings, data in caches:
            off = vaddr_to_offset(mappings, load_addr)
            if off is not None and off + 32 <= len(data) and data[off:off + 4] == b'\xcf\xfa\xed\xfe':
                chosen = (mappings, data, off)
                break
        if chosen is None:
            continue
        mappings, data, off = chosen
        p = path_data.find(b'\0', path_off)
        if p < 0:
            continue
        path = path_data[path_off:p].decode('utf-8', 'replace')
        ncmds = struct.unpack_from('<I', data, off + 16)[0]
        cmd = off + 32
        linkedit_delta = 0
        trie_off = trie_size = 0
        symtab = None
        for _ in range(ncmds):
            c, sz = struct.unpack_from('<II', data, cmd)
            if c == LC_SEGMENT_64 and data[cmd + 8:cmd + 24] == b'__LINKEDIT' + b'\0' * 6:
                vmaddr, vmsize, fileoff, filesize = struct.unpack_from('<QQQQ', data, cmd + 24)
                linkedit_delta = vmaddr - fileoff
            elif c == LC_DYLD_EXPORTS_TRIE:
                trie_off, trie_size = struct.unpack_from('<II', data, cmd + 8)
            elif c == LC_SYMTAB:
                symoff, nsyms, stroff, strsize = struct.unpack_from('<IIII', data, cmd + 8)
                symtab = (symoff, nsyms, stroff, strsize)
            cmd += sz
        syms = set()
        if trie_size and trie_size < 64 * 1024 * 1024:
            # linkedit_delta + trie_off is a cache virtual address in the shared
            # __LINKEDIT region (usually the last subcache).
            ld_data, start = global_vaddr_to_offset(caches, linkedit_delta + trie_off)
            if start is not None and start + trie_size <= len(ld_data):
                syms.update(trie_symbols(ld_data[start:start + trie_size]))
        if symtab:
            symoff, nsyms, stroff, strsize = symtab
            # LC_SYMTAB file offsets are relative to the shared __LINKEDIT subcache.
            for _, ld_data in caches:
                if symoff + nsyms * 16 > len(ld_data) or stroff + strsize > len(ld_data):
                    continue
                for i in range(nsyms):
                    n_strx, n_type, n_sect, n_desc, n_value = struct.unpack_from('<IBBHQ', ld_data, symoff + i * 16)
                    if (n_type & 0x0E) != 0x0E or not (n_type & 0x01):  # N_SECT | N_EXT
                        continue
                    e = ld_data.find(b'\0', stroff + n_strx)
                    if e > stroff + n_strx:
                        syms.add(ld_data[stroff + n_strx:e].decode('utf-8', 'replace'))
                break
        if syms:
            results.setdefault(path, set()).update(syms)
    lines = []
    for path in sorted(results):
        for sym in sorted(results[path]):
            lines.append(f'{path}\t{sym}')
    OUT.write_text('\n'.join(lines) + '\n')
    print(f'{len(results)} images, {len(lines)} exported symbols -> {OUT}')


if __name__ == '__main__':
    main()
