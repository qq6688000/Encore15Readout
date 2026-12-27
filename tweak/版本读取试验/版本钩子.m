#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>
#import <objc/runtime.h>
#import "版本策略.h"
#import "GeneratedTargets.h"
#include <fcntl.h>
#include <unistd.h>
#include <string.h>
#include <errno.h>
#include <sys/stat.h>

/* Exact-process, direct readout probe only. No AMS requests, install-decision hooks,
   App Store payload edits, system daemons, launchd or SpringBoard are touched. */
static const char *const kModePath = "/private/var/tmp/encore15-version.mode";
static Encore15VersionMode gMode = Encore15ModeReal;
static NSOperatingSystemVersion (*gOldOperatingVersion)(id, SEL);
static NSString *(*gOldOperatingVersionString)(id, SEL);
static BOOL (*gOldOperatingAtLeast)(id, SEL, NSOperatingSystemVersion);
static NSString *(*gOldDeviceSystemVersion)(id, SEL);

static NSOperatingSystemVersion syntheticVersion(void) {
    return (NSOperatingSystemVersion){ (NSInteger)gMode, 0, 0 };
}
static NSOperatingSystemVersion versionHook(id self, SEL cmd) {
    return gMode == Encore15ModeReal ? gOldOperatingVersion(self, cmd) : syntheticVersion();
}
static NSString *versionStringHook(id self, SEL cmd) {
    if (gMode == Encore15ModeReal) return gOldOperatingVersionString(self, cmd);
    return [NSString stringWithFormat:@"Version %ld.0 (Encore readout test)", (long)gMode];
}
static BOOL atLeastHook(id self, SEL cmd, NSOperatingSystemVersion wanted) {
    if (gMode == Encore15ModeReal) return gOldOperatingAtLeast(self, cmd, wanted);
    NSOperatingSystemVersion shown = syntheticVersion();
    if (wanted.majorVersion != shown.majorVersion) return wanted.majorVersion < shown.majorVersion;
    if (wanted.minorVersion != shown.minorVersion) return wanted.minorVersion < shown.minorVersion;
    return wanted.patchVersion <= shown.patchVersion;
}
static NSString *deviceVersionHook(id self, SEL cmd) {
    if (gMode == Encore15ModeReal) return gOldDeviceSystemVersion(self, cmd);
    return [NSString stringWithFormat:@"%ld.0", (long)gMode];
}
static IMP replaceInstanceMethod(Class cls, SEL sel, IMP replacement) {
    Method method = cls ? class_getInstanceMethod(cls, sel) : NULL;
    return method ? method_setImplementation(method, replacement) : NULL;
}
static BOOL exactTarget(NSString *bundleID) {
    if (![bundleID isKindOfClass:NSString.class]) return NO;
    for (NSUInteger i = 0; i < ENCORE15_TARGET_COUNT; ++i)
        if ([bundleID isEqualToString:[NSString stringWithUTF8String:ENCORE15_TARGET_AT(i)]]) return YES;
    return NO;
}
static Encore15VersionMode readMode(void) {
    int fd = open(kModePath, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) return Encore15ModeReal;
    struct stat st;
    if (fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_size > 8) { close(fd); return Encore15ModeReal; }
    char bytes[16]; ssize_t n = read(fd, bytes, sizeof(bytes)); int saved = errno; close(fd); errno = saved;
    if (n <= 0 || n >= (ssize_t)sizeof(bytes)) return Encore15ModeReal;
    return Encore15ParseMode(bytes, (size_t)n);
}
__attribute__((constructor)) static void start(void) {
    /* Guard on the real host before installing any readout hooks. */
    if (NSProcessInfo.processInfo.operatingSystemVersion.majorVersion != 15) return;
    NSString *bundleID = NSBundle.mainBundle.bundleIdentifier;
    if (!exactTarget(bundleID)) return;
    gMode = readMode();
    if (gMode == Encore15ModeReal) return;
    Class process = object_getClass(NSProcessInfo.processInfo);
    Class device = objc_getClass("UIDevice");
    SEL operating = @selector(operatingSystemVersion);
    SEL operatingString = @selector(operatingSystemVersionString);
    SEL atLeast = @selector(isOperatingSystemAtLeastVersion:);
    SEL systemVersion = sel_registerName("systemVersion");
    Method methods[] = {
        process ? class_getInstanceMethod(process, operating) : NULL,
        process ? class_getInstanceMethod(process, operatingString) : NULL,
        process ? class_getInstanceMethod(process, atLeast) : NULL,
        device ? class_getInstanceMethod(device, systemVersion) : NULL
    };
    for (NSUInteger i = 0; i < sizeof(methods) / sizeof(methods[0]); ++i)
        if (!methods[i] || !method_getImplementation(methods[i])) { gMode = Encore15ModeReal; return; }
    gOldOperatingVersion = (void *)replaceInstanceMethod(process, operating, (IMP)versionHook);
    gOldOperatingVersionString = (void *)replaceInstanceMethod(process, operatingString, (IMP)versionStringHook);
    gOldOperatingAtLeast = (void *)replaceInstanceMethod(process, atLeast, (IMP)atLeastHook);
    gOldDeviceSystemVersion = (void *)replaceInstanceMethod(device, systemVersion, (IMP)deviceVersionHook);
    if (!gOldOperatingVersion || !gOldOperatingVersionString || !gOldOperatingAtLeast || !gOldDeviceSystemVersion)
        gMode = Encore15ModeReal;
}
