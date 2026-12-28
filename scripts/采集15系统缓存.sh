#!/bin/sh
# RootHide 只读采集 iPhone14,3 / iOS15.5 系统共享缓存供移植分析。
# 不安装、修改系统文件、不重启、不收集任何凭证。
set -eu
umask 077
MODEL_EXPECTED=iPhone14,3
BUILD_EXPECTED=19F77
VERSION_EXPECTED=15.5
CACHE_DIR=/System/Library/Caches/com.apple.dyld
BASE=dyld_shared_cache_arm64e
OUT_DIR=/var/mobile/Media
OUT="$OUT_DIR/Encore15-iPhone14,3-19F77-cache.tar.gz"
INFO="$OUT_DIR/Encore15-iPhone14,3-19F77-device-info.txt"

[ "$(id -u)" = 0 ] || { echo '请在 RootHide root shell 执行；本脚本仅读取系统缓存并写出一个归档。' >&2; exit 2; }
command -v tar >/dev/null 2>&1 || { echo '缺少 tar。' >&2; exit 2; }
command -v gzip >/dev/null 2>&1 || { echo '缺少 gzip。' >&2; exit 2; }
SYSTEM_VERSION_PLIST=/System/Library/CoreServices/SystemVersion.plist
if command -v sw_vers >/dev/null 2>&1; then
    VERSION=$(sw_vers -productVersion)
    BUILD=$(sw_vers -buildVersion)
elif command -v plutil >/dev/null 2>&1; then
    VERSION=$(plutil -extract ProductVersion raw -o - "$SYSTEM_VERSION_PLIST" 2>/dev/null || true)
    BUILD=$(plutil -extract ProductBuildVersion raw -o - "$SYSTEM_VERSION_PLIST" 2>/dev/null || true)
else
    echo '缺少 sw_vers/plutil，无法核对版本与 build；拒绝猜测目标。' >&2
    exit 2
fi
MODEL=$(sysctl -n hw.machine 2>/dev/null || true)
KERNEL=$(uname -r)
printf '检测到机型=%s iOS=%s build=%s kernel=%s\n' "$MODEL" "$VERSION" "$BUILD" "$(uname -r)"
[ "$MODEL" = "$MODEL_EXPECTED" ] || { echo "型号不符：预期 $MODEL_EXPECTED；拒绝打包。" >&2; exit 3; }
[ "$VERSION" = "$VERSION_EXPECTED" ] || { echo "系统版本不符：预期 $VERSION_EXPECTED；拒绝打包。" >&2; exit 3; }
[ "$BUILD" = "$BUILD_EXPECTED" ] || { echo "Build 不符：预期 $BUILD_EXPECTED；拒绝打包。" >&2; exit 3; }
[ -f "$CACHE_DIR/$BASE" ] || { echo "目标主 cache 不存在：$CACHE_DIR/$BASE" >&2; exit 4; }
set --
count=0
for file in "$CACHE_DIR/$BASE" "$CACHE_DIR/$BASE".*; do
    [ -f "$file" ] || continue
    name=${file##*/}
    case "$name" in
        *.symbols|*.map|*.atlas) continue ;;
    esac
    set -- "$@" "$file"
    count=$((count + 1))
done
[ "$count" -gt 0 ] || { echo '没有找到共享缓存文件。' >&2; exit 4; }
total=0
for file in "$CACHE_DIR/$BASE" "$CACHE_DIR/$BASE".*; do
    [ -f "$file" ] || continue
    name=${file##*/}
    case "$name" in *.symbols|*.map|*.atlas) continue ;; esac
    size=$(stat -f '%z' "$file" 2>/dev/null || wc -c < "$file")
    total=$((total + size))
done
need=$((total + total / 100 + 10485760))
free=$(df -k "$OUT_DIR" 2>/dev/null | tail -1 | awk '{print $4 * 1024}')
[ -n "$free" ] && [ "$free" -ge "$need" ] || { echo "/var/mobile/Media 剩余空间不足以安全写完整 cache 归档；至少需要约 $((need / 1024 / 1024)) MiB。" >&2; exit 6; }
mkdir -p "$OUT_DIR"
[ ! -e "$OUT" ] || { echo "输出已存在，避免覆盖：$OUT" >&2; exit 5; }
{
    printf 'product_type=%s\n' "$MODEL"
    printf 'product_version=%s\n' "$VERSION"
    printf 'build=%s\n' "$BUILD"
    printf 'kernel=%s\n' "$(uname -r)"
    printf 'cache_directory=%s\n' "$CACHE_DIR"
    printf 'cache_files=%s\n' "$count"
    printf 'root_hide_packages:\n'
    if command -v dpkg-query >/dev/null 2>&1; then
        dpkg-query -W -f='${Package} ${Version}\n' 2>/dev/null | grep -Ei 'roothide|ellekit|bootstrap|procursus' || true
    else
        echo 'dpkg-query unavailable'
    fi
} > "$INFO"
tar -czf "$OUT" -C / "$@" "$INFO"
ls -lh "$OUT" "$INFO"
echo '采集完成。请把 .tar.gz 归档和 device-info.txt 一并作为文件发回；不要在设备上安装任何东西。'
