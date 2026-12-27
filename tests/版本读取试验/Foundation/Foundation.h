#ifndef ENCORE15_TEST_FOUNDATION_H
#define ENCORE15_TEST_FOUNDATION_H
typedef long NSInteger;
typedef unsigned long NSUInteger;
typedef signed char BOOL;
#define YES ((BOOL)1)
#define NO ((BOOL)0)
#define nil ((id)0)
typedef struct objc_class *Class;
typedef struct objc_selector *SEL;
typedef struct objc_object *id;
typedef struct { NSInteger majorVersion, minorVersion, patchVersion; } NSOperatingSystemVersion;
@interface NSObject
+ (Class)class;
- (BOOL)isKindOfClass:(Class)c;
@end
@interface NSString : NSObject
+ (instancetype)stringWithUTF8String:(const char *)s;
+ (instancetype)stringWithFormat:(NSString *)f, ...;
- (BOOL)isEqualToString:(NSString *)s;
@property(readonly) NSUInteger length;
@end
@interface NSBundle : NSObject
+ (instancetype)mainBundle;
@property(readonly) NSString *bundleIdentifier;
@end
@interface NSProcessInfo : NSObject
+ (instancetype)processInfo;
@property(readonly) NSOperatingSystemVersion operatingSystemVersion;
- (BOOL)isOperatingSystemAtLeastVersion:(NSOperatingSystemVersion)v;
@property(readonly) NSString *operatingSystemVersionString;
@end
#endif
