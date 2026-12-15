/*
 * aq_clock.h - Gio he thong (dong bo SNTP) dang giay Unix, khong dung <time.h>
 * (MISRA C:2012 Rule 21.10). Chua dong bo -> 0 (khong ghi lich su).
 */
#ifndef AQ_CLOCK_H
#define AQ_CLOCK_H

#include <stdint.h>

/* Moc hop le toi thieu: 2023-11-14. Nho hon -> dong ho chua duoc SNTP dat. */
#define AQ_EPOCH_MIN_S 1700000000U

uint32_t aq_clock_now_s(void);

#endif /* AQ_CLOCK_H */
