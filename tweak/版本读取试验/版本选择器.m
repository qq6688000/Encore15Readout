#import <Foundation/Foundation.h>
#import <CoreFoundation/CoreFoundation.h>
#import "GeneratedTargets.h"
#include <stdio.h>
#include <string.h>

static BOOL listedTarget(const char *arg) {
    if (!arg || !*arg) return NO;
    for (NSUInteger i = 0; i < ENCORE15_TARGET_COUNT; ++i)
        if (strcmp(arg, ENCORE15_TARGET_AT(i)) == 0) return YES;
    return NO;
}

int main(int argc, char *argv[]) {
    if (argc != 3 || !listedTarget(argv[1]) ||
        (strcmp(argv[2], "real") != 0 && strcmp(argv[2], "26") != 0 && strcmp(argv[2], "27") != 0)) {
        fprintf(stderr, "用法: Encore15Version <明确列出的 Bundle ID> real|26|27\n");
        return 2;
    }
    CFStringRef domain = CFStringCreateWithCString(kCFAllocatorDefault, argv[1], kCFStringEncodingUTF8);
    if (!domain) { fprintf(stderr, "无效的目标标识。\n"); return 2; }
    CFStringRef key = CFSTR("Encore15ReadoutVersion");
    CFPropertyListRef value = NULL;
    int32_t selected = 0;
    if (strcmp(argv[2], "26") == 0) selected = 26;
    else if (strcmp(argv[2], "27") == 0) selected = 27;
    if (selected) value = CFNumberCreate(kCFAllocatorDefault, kCFNumberSInt32Type, &selected);
    CFPreferencesSetValue(key, value, domain, kCFPreferencesCurrentUser, kCFPreferencesAnyHost);
    Boolean ok = CFPreferencesSynchronize(domain, kCFPreferencesCurrentUser, kCFPreferencesAnyHost);
    if (value) CFRelease(value);
    CFRelease(domain);
    if (!ok) { fprintf(stderr, "写入目标 App 偏好失败；读数仍应为真实版本。\n"); return 1; }
    printf("%s 的版本读取模式已设为 %s；仅影响重新启动后的目标进程。\n", argv[1], argv[2]);
    return 0;
}
