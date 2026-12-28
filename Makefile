# Encore Lite iOS 15 精简版 0.4.14-15.3
# 兼容库由 iOS 15 dyld shared cache 重建，其余组件逐字节取自官方 0.4.14。
# 打包走 Theos 自带 dm.pl（不做真机写操作）。
PKG = local.muzi.encore-lite-safe15
VERSION = 0.4.14-15.3
DM = /Users/muzi/theos/bin/dm.pl
# dm.pl 在 layout/ 内执行，输出目录相对 layout/ 解析
OUTDIR = ../../../输出成果

.PHONY: sync package check

sync:
	python3 package_ios15.py

package: sync
	cd layout && $(DM) -Zgzip -b . $(OUTDIR)/$(PKG)_$(VERSION).deb

check:
	bash /Users/muzi/iOSDev/check_deb.sh /Users/muzi/iOSDev/deb/输出成果/$(PKG)_$(VERSION).deb
