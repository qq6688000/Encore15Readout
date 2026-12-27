#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
SRC="$ROOT/tweak/版本读取试验"
STUB="$ROOT/tests/版本读取试验"
cd "$SRC"
cc -std=c11 -Wall -Wextra -Werror "$SRC/版本策略测试.c" -o /tmp/encore15-policy-test
/tmp/encore15-policy-test
python3 "$SRC/生成器测试.py"
cd "$SRC"
python3 生成目标过滤器.py
clang -target arm64-apple-ios15.0 -fobjc-runtime=ios-15.0 -fobjc-arc -fsyntax-only -Wall -Wextra \
  -I "$STUB" -I "$SRC" 版本钩子.m 版本选择器.m
python3 - <<'PY'
import plistlib
from pathlib import Path
p = plistlib.loads(Path('Encore15Readout.plist').read_bytes())
assert p['Filter']['Bundles'] == ['com.apple.AppStore', 'com.apple.TestFlight']
assert set(p['Filter']) == {'Bundles'}
fields = dict(line.split(': ', 1) for line in Path('control').read_text().splitlines() if ': ' in line and not line.startswith(' '))
assert fields['Version'] == '0.1.0-2'
assert fields['Architecture'] == 'iphoneos-arm64e'
print('过滤器和版本/架构元数据检查通过。')
PY
printf '通过：选择逻辑、目标过滤器、plist 和 Objective-C 15.0 语法探针。\n'
printf '注意：测试桩不替代 Apple SDK/ABI、Theos 链接或越狱实机验收。\n'
