#ifndef ENCORE15_TEST_RUNTIME_H
#define ENCORE15_TEST_RUNTIME_H
#include <stddef.h>
typedef void (*IMP)(void);
typedef struct objc_method *Method;
Class object_getClass(id object);
Class objc_getClass(const char *name);
SEL sel_registerName(const char *name);
Method class_getInstanceMethod(Class cls, SEL sel);
IMP method_getImplementation(Method method);
IMP method_setImplementation(Method method, IMP imp);
#endif
