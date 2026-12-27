#ifndef ENCORE15_TEST_COREFOUNDATION_H
#define ENCORE15_TEST_COREFOUNDATION_H
#include <stdint.h>
typedef const void *CFTypeRef;
typedef const void *CFStringRef;
typedef const void *CFPropertyListRef;
typedef const void *CFNumberRef;
typedef unsigned long CFTypeID;
typedef unsigned char Boolean;
typedef long CFIndex;
typedef enum { kCFNumberSInt32Type = 3, kCFNumberIntType = 9 } CFNumberType;
#define CFSTR(s) ((CFStringRef)(s))
#define kCFAllocatorDefault ((void *)0)
#define kCFPreferencesCurrentUser CFSTR("CurrentUser")
#define kCFPreferencesAnyHost CFSTR("AnyHost")
CFTypeID CFGetTypeID(CFTypeRef v);
CFTypeID CFNumberGetTypeID(void);
Boolean CFNumberIsFloatType(CFNumberRef n);
Boolean CFNumberGetValue(CFNumberRef n, CFNumberType t, void *out);
void CFRelease(CFTypeRef v);
CFPropertyListRef CFPreferencesCopyValue(CFStringRef key, CFStringRef domain, CFStringRef user, CFStringRef host);
void CFPreferencesSetValue(CFStringRef key, CFPropertyListRef value, CFStringRef domain, CFStringRef user, CFStringRef host);
Boolean CFPreferencesSynchronize(CFStringRef domain, CFStringRef user, CFStringRef host);
CFStringRef CFStringCreateWithCString(void *allocator, const char *s, unsigned int encoding);
CFPropertyListRef CFNumberCreate(void *allocator, CFNumberType type, const void *value);
#define kCFStringEncodingUTF8 0x08000100
#endif
