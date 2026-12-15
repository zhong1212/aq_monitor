/*
 * aq_clock.c - Doc gio he thong qua gettimeofday() cua newlib/ESP-IDF
 * (API nen tang, khai bao trong <sys/time.h>, khong thuoc <time.h>).
 */
#include "aq_clock.h"
#include <stddef.h>
#include <sys/time.h>

uint32_t aq_clock_now_s(void)
{
    struct timeval tv;
    uint32_t now = 0U;

    if (gettimeofday(&tv, NULL) == 0) {
        const int64_t sec = (int64_t)tv.tv_sec;
        if ((sec >= (int64_t)AQ_EPOCH_MIN_S) && (sec <= (int64_t)UINT32_MAX)) {
            now = (uint32_t)sec;
        }
    }
    return now;
}
