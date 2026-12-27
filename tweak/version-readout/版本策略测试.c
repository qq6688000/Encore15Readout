#include "版本策略.h"
#include <assert.h>
#include <string.h>
int main(void) {
    assert(Encore15ParseMode(NULL, 0) == Encore15ModeReal);
    assert(Encore15ParseMode("real", 4) == Encore15ModeReal);
    assert(Encore15ParseMode("26", 2) == Encore15Mode26);
    assert(Encore15ParseMode("27\n", 3) == Encore15Mode27);
    assert(Encore15ParseMode(" 26 \r\n", 6) == Encore15Mode26);
    assert(Encore15ParseMode("25", 2) == Encore15ModeReal);
    assert(Encore15ParseMode("260", 3) == Encore15ModeReal);
    assert(Encore15ParseMode("27junk", 6) == Encore15ModeReal);
    assert(Encore15ParseMode("REAL", 4) == Encore15ModeReal);
    assert(Encore15ParseMode("", 0) == Encore15ModeReal);
    return 0;
}
