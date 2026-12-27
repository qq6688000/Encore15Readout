#ifndef ENCORE15_VERSION_POLICY_H
#define ENCORE15_VERSION_POLICY_H
#include <stddef.h>

typedef enum { Encore15ModeReal = 0, Encore15Mode26 = 26, Encore15Mode27 = 27 } Encore15VersionMode;

/* Fail closed: only integral OS majors 26/27 enable a synthetic readout. */
static inline Encore15VersionMode Encore15ModeFromMajor(int major) {
    if (major == 26) return Encore15Mode26;
    if (major == 27) return Encore15Mode27;
    return Encore15ModeReal;
}
#endif
