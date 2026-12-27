#!/usr/bin/env python3
"""Generate exact, conservative target process filters from 目标应用.txt."""
from pathlib import Path
import os
import re
import sys

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / '目标应用.txt'
HEADER = ROOT / 'GeneratedTargets.h'
FILTER = ROOT / 'Encore15Readout.plist'
PATTERN = re.compile(r'^[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)+$')
REQUIRED = ('com.apple.AppStore', 'com.apple.TestFlight')

def atomic(path, text):
    temp = path.with_name('.' + path.name + '.new')
    temp.write_text(text, encoding='utf-8')
    os.replace(temp, path)

def load_targets(path):
    if not path.is_file():
        raise ValueError('缺少目标应用.txt')
    result = []
    for number, raw in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
        value = raw.strip()
        if not value or value.startswith('#'):
            continue
        if value == '*' or not PATTERN.fullmatch(value):
            raise ValueError(f'第 {number} 行 Bundle ID 无效；拒绝通配/猜测目标: {value!r}')
        if value in result:
            raise ValueError(f'第 {number} 行 ID 重复: {value}')
        result.append(value)
    missing = [x for x in REQUIRED if x not in result]
    if missing:
        raise ValueError('缺少指定的 Apple 客户端: ' + ', '.join(missing))
    return result

def main():
    targets = load_targets(SOURCE)
    array = ',\n'.join('    "' + x + '"' for x in targets)
    header = ('#ifndef ENCORE15_GENERATED_TARGETS_H\n#define ENCORE15_GENERATED_TARGETS_H\n'
              '#define ENCORE15_TARGET_COUNT ' + str(len(targets)) + '\n'
              '#define ENCORE15_TARGET_AT(i) kEncore15TargetBundles[(i)]\n'
              'static const char *const kEncore15TargetBundles[] = {\n' + array + '\n};\n#endif\n')
    bundle_xml = ''.join('        <string>' + x + '</string>\n' for x in targets)
    plist = '''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict><key>Filter</key><dict><key>Bundles</key><array>
''' + bundle_xml + '''    </array></dict></dict></plist>
'''
    atomic(HEADER, header)
    atomic(FILTER, plist)
    print(f'通过：{len(targets)} 个精确进程标识，未使用通配符。')

if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError) as e:
        print(f'目标检查失败：{e}', file=sys.stderr)
        raise SystemExit(1)
