// iOS 15 libobjc ARC ABI 兼容层。
// 官方 EncoreLite 0.4.14 控制 App 由 iOS 16+ SDK 编译，引用了 iOS 15.5 libobjc 不存在的
// 30 个 ARC 符号：_objc_claimAutoreleasedReturnValue 与 _objc_retain_xN / _objc_release_xN。
// 前者与 iOS 15 的 _objc_retainAutoreleasedReturnValue 语义等价。
//
// iOS 16 的 objc_retain_xN ABI：把对象放在 xN 中传入，返回 retain 后的对象到 x0，
// 且保持 x0 以外的所有寄存器（含 xN 本身）不变。因此 retain 变体绝不能恢复 x0，
// 否则调用方拿到的 x0 是调用前的旧值（例如 self 而非 indexPath），后续消息会发给
// 错误对象并触发 doesNotRecognizeSelector。objc_release_xN 无返回值，需完整恢复 x0。
// 为杜绝任何跨 ABI 寄存器污染，两个宏都保存/恢复全部 x1-x18、x19-x28、x30、q0-q7。

.text
.p2align 2

// 不能用 .set 间接别名：dyld4 会报 "re-export ordinal -2 out of range"。
// 必须导出真实代码；尾调用与 iOS 16 的 objc_claimAutoreleasedReturnValue 语义等价。
.globl _objc_claimAutoreleasedReturnValue
_objc_claimAutoreleasedReturnValue:
    b _objc_retainAutoreleasedReturnValue

// retain_xN：保存 x1-x18、x19-x28、x30、q0-q7（368B）；x0 作为返回值不保存/不恢复。
.macro ARC_RETAIN_REG name, reg
.globl _objc_retain_\name
_objc_retain_\name:
    stp x1, x2, [sp, #-368]!
    stp x3, x4, [sp, #16]
    stp x5, x6, [sp, #32]
    stp x7, x8, [sp, #48]
    stp x9, x10, [sp, #64]
    stp x11, x12, [sp, #80]
    stp x13, x14, [sp, #96]
    stp x15, x16, [sp, #112]
    stp x17, x18, [sp, #128]
    stp x19, x20, [sp, #144]
    stp x21, x22, [sp, #160]
    stp x23, x24, [sp, #176]
    stp x25, x26, [sp, #192]
    stp x27, x28, [sp, #208]
    stp x30, xzr, [sp, #224]
    stp q0, q1, [sp, #240]
    stp q2, q3, [sp, #272]
    stp q4, q5, [sp, #304]
    stp q6, q7, [sp, #336]
    mov x0, \reg
    bl _objc_retain
    ldp q6, q7, [sp, #336]
    ldp q4, q5, [sp, #304]
    ldp q2, q3, [sp, #272]
    ldp q0, q1, [sp, #240]
    ldp x30, xzr, [sp, #224]
    ldp x27, x28, [sp, #208]
    ldp x25, x26, [sp, #192]
    ldp x23, x24, [sp, #176]
    ldp x21, x22, [sp, #160]
    ldp x19, x20, [sp, #144]
    ldp x17, x18, [sp, #128]
    ldp x15, x16, [sp, #112]
    ldp x13, x14, [sp, #96]
    ldp x11, x12, [sp, #80]
    ldp x9, x10, [sp, #64]
    ldp x7, x8, [sp, #48]
    ldp x5, x6, [sp, #32]
    ldp x3, x4, [sp, #16]
    ldp x1, x2, [sp], #368
    ret
.endm

// release_xN：无返回值，x0 与所有寄存器一律完整恢复。
.macro ARC_RELEASE_REG name, reg
.globl _objc_release_\name
_objc_release_\name:
    stp x0, x1, [sp, #-368]!
    stp x2, x3, [sp, #16]
    stp x4, x5, [sp, #32]
    stp x6, x7, [sp, #48]
    stp x8, x9, [sp, #64]
    stp x10, x11, [sp, #80]
    stp x12, x13, [sp, #96]
    stp x14, x15, [sp, #112]
    stp x16, x17, [sp, #128]
    stp x18, x19, [sp, #144]
    stp x20, x21, [sp, #160]
    stp x22, x23, [sp, #176]
    stp x24, x25, [sp, #192]
    stp x26, x27, [sp, #208]
    stp x28, x30, [sp, #224]
    stp q0, q1, [sp, #240]
    stp q2, q3, [sp, #272]
    stp q4, q5, [sp, #304]
    stp q6, q7, [sp, #336]
    mov x0, \reg
    bl _objc_release
    ldp q6, q7, [sp, #336]
    ldp q4, q5, [sp, #304]
    ldp q2, q3, [sp, #272]
    ldp q0, q1, [sp, #240]
    ldp x28, x30, [sp, #224]
    ldp x26, x27, [sp, #208]
    ldp x24, x25, [sp, #192]
    ldp x22, x23, [sp, #176]
    ldp x20, x21, [sp, #160]
    ldp x18, x19, [sp, #144]
    ldp x16, x17, [sp, #128]
    ldp x14, x15, [sp, #112]
    ldp x12, x13, [sp, #96]
    ldp x10, x11, [sp, #80]
    ldp x8, x9, [sp, #64]
    ldp x6, x7, [sp, #48]
    ldp x4, x5, [sp, #32]
    ldp x2, x3, [sp, #16]
    ldp x0, x1, [sp], #368
    ret
.endm

ARC_RETAIN_REG x1,  x1
ARC_RETAIN_REG x2,  x2
ARC_RETAIN_REG x3,  x3
ARC_RETAIN_REG x4,  x4
ARC_RETAIN_REG x8,  x8
ARC_RETAIN_REG x9,  x9
ARC_RETAIN_REG x19, x19
ARC_RETAIN_REG x20, x20
ARC_RETAIN_REG x21, x21
ARC_RETAIN_REG x22, x22
ARC_RETAIN_REG x23, x23
ARC_RETAIN_REG x24, x24
ARC_RETAIN_REG x25, x25
ARC_RETAIN_REG x26, x26
ARC_RETAIN_REG x27, x27
ARC_RETAIN_REG x28, x28

ARC_RELEASE_REG x1,  x1
ARC_RELEASE_REG x8,  x8
ARC_RELEASE_REG x9,  x9
ARC_RELEASE_REG x19, x19
ARC_RELEASE_REG x20, x20
ARC_RELEASE_REG x21, x21
ARC_RELEASE_REG x22, x22
ARC_RELEASE_REG x23, x23
ARC_RELEASE_REG x24, x24
ARC_RELEASE_REG x25, x25
ARC_RELEASE_REG x26, x26
ARC_RELEASE_REG x27, x27
ARC_RELEASE_REG x28, x28
