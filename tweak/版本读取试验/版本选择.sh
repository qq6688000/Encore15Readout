#!/bin/sh
set -eu
mode=${1-}
case "$mode" in
  real|26|27) ;;
  *) printf '用法: %s real|26|27\n' "$0" >&2; exit 2 ;;
esac
file=/private/var/tmp/encore15-version.mode
umask 077
tmp="$file.$$.new"
trap 'rm -f "$tmp"' EXIT HUP INT TERM
printf '%s\n' "$mode" > "$tmp"
chmod 0644 "$tmp"
mv -f "$tmp" "$file"
printf '版本读取模式已设为 %s；仅对下一次启动的明确目标进程生效。\n' "$mode"
