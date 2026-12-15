/*
 * hist_ring.h - Lich su 24 gio trong RAM (MISRA C:2012)
 *
 * Moi phut mot ban ghi da lam tron (trung binh phut do sensor_task tinh).
 * 1440 ban ghi x 16 byte = 23 KB -> dat trong PSRAM/RAM tinh, khong malloc.
 * Thay cho SQLite cua ban Raspberry Pi cu. Mat dien -> mat lich su (chap nhan;
 * chi profile va cau hinh duoc luu NVS).
 * Gia tri luu dang so nguyen x10 de khong dung float trong vong ghi.
 */
#ifndef HIST_RING_H
#define HIST_RING_H

#include <stdbool.h>
#include <stdint.h>
#include "aq_buf.h"

#define AQH_CAP 1440U   /* 24 h x 60 phut */

typedef struct {
    uint32_t ts;        /* Unix time (giay), 0 = chua dong bo SNTP */
    int16_t  pm1_x10;
    int16_t  pm25_x10;
    int16_t  pm10_x10;
    int16_t  temp_x10;
    uint16_t co2;
    uint16_t rh_x10;
} aq_minute_t;

typedef struct {
    aq_minute_t rec[AQH_CAP];
    uint32_t    head;    /* vi tri se ghi tiep */
    uint32_t    count;   /* so ban ghi hop le, <= AQH_CAP */
} aq_hist_t;

void aqh_init(aq_hist_t *h);
void aqh_push(aq_hist_t *h, const aq_minute_t *m);

/* Ghi mang JSON [[ts,val],...] cua 'metric' (ten da qua aqv_metric)
 * cho cac ban ghi co ts >= now - hours*3600. Tra ve so diem da ghi.
 * Het bo dem -> cat, b->overflow = true (nguoi goi tra 500). */
uint32_t aqh_query(const aq_hist_t *h, const char *metric, uint32_t now,
                   uint32_t hours, aq_buf_t *b);

#endif /* HIST_RING_H */
