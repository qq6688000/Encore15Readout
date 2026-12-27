#include "版本策略.h"
#include <assert.h>
int main(void) {
    assert(Encore15ModeFromMajor(0) == Encore15ModeReal);
    assert(Encore15ModeFromMajor(15) == Encore15ModeReal);
    assert(Encore15ModeFromMajor(25) == Encore15ModeReal);
    assert(Encore15ModeFromMajor(26) == Encore15Mode26);
    assert(Encore15ModeFromMajor(27) == Encore15Mode27);
    assert(Encore15ModeFromMajor(28) == Encore15ModeReal);
    assert(Encore15ModeFromMajor(-1) == Encore15ModeReal);
    return 0;
}
