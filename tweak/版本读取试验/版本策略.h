#ifndef ENCORE15_VERSION_POLICY_H
#define ENCORE15_VERSION_POLICY_H
#include <stddef.h>

typedef enum { Encore15ModeReal = 0, Encore15Mode26 = 26, Encore15Mode27 = 27 } Encore15VersionMode;

/* Fail closed: only exact persisted values enable a synthetic OS major version. */
static inline Encore15VersionMode Encore15ParseMode(const char *s, size_t n) {
    if (!s) return Encore15ModeReal;
    while (n && (*s == ' ' || *s == '\t' || *s == '\r' || *s == '\n')) { ++s; --n; }
    while (n && (s[n - 1] == ' ' || s[n - 1] == '\t' || s[n - 1] == '\r' || s[n - 1] == '\n')) --n;
    if (n == 2 && s[0] == '2' && s[1] == '6') return Encore15Mode26;
    if (n == 2 && s[0] == '2' && s[1] == '7') return Encore15Mode27;
    if (n == 4 && s[0] == 'r' && s[1] == 'e' && s[2] == 'a' && s[3] == 'l') return Encore15ModeReal;
    return Encore15ModeReal;
}
#endif
