#ifndef ENCORE15_TEST_UIKIT_H
#define ENCORE15_TEST_UIKIT_H
#import <Foundation/Foundation.h>
@interface UIDevice : NSObject
+ (instancetype)currentDevice;
@property(readonly) NSString *systemVersion;
@end
#endif
