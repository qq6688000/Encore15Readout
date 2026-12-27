THEOS ?= /opt/theos
TARGET := iphone:clang:latest:15.0
ARCHS := arm64 arm64e
THEOS_PACKAGE_SCHEME := roothide

include $(THEOS)/makefiles/common.mk
TWEAK_NAME := Encore15Readout
Encore15Readout_FILES := 版本钩子.m
Encore15Readout_FRAMEWORKS := Foundation UIKit
Encore15Readout_CFLAGS := -fobjc-arc -Wall -Wextra
Encore15Readout_LDFLAGS := -install_name @loader_path/.jbroot/Library/MobileSubstrate/DynamicLibraries/Encore15Readout.dylib

before-all::
	python3 生成目标过滤器.py

include $(THEOS_MAKE_PATH)/tweak.mk
