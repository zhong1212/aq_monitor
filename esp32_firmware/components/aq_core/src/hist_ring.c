/*
 * hist_ring.c - Lich su 24 gio dang vong tron (MISRA C:2012)
 */
#include "hist_ring.h"

void aqh_init(aq_hist_t *h)
{
    if (h != NULL) {
        h->head = 0U;
        h->count = 0U;
    }
}

void aqh_push(aq_hist_t *h, const aq_minute_t *m)
{
    if ((h != NULL) && (m != NULL)) {
        uint32_t last = (h->head + AQH_CAP - 1U) % AQH_CAP;
        if ((h->count > 0U) && (m->ts != 0U) && ((h->rec[last].ts / 60U) == (m->ts / 60U))) {
            h->rec[last] = *m;      /* cung phut (vd sensor_task khoi dong lai) -> ghi de */
        } else {
            h->rec[h->head] = *m;
            h->head = (h->head + 1U) % AQH_CAP;
            if (h->count < AQH_CAP) {
                h->count++;
            }
        }
    }
}

/* Gia tri x10 -> ghi "12.3" ; co2 ghi so nguyen. */
static void put_x10(aq_buf_t *b, int32_t v)
{
    int32_t a = v;
    if (a < 0) {
        aq_buf_char(b, '-');
        a = -a;
    }
    aq_buf_i32(b, a / 10);
    aq_buf_char(b, '.');
    aq_buf_u32(b, (uint32_t)a % 10U, 1U);
}

static void put_metric(aq_buf_t *b, const aq_minute_t *r, const char *metric)
{
    if (aq_streq(metric, "co2")) {
        aq_buf_u32(b, (uint32_t)r->co2, 1U);
    } else if (aq_streq(metric, "pm1")) {
        put_x10(b, (int32_t)r->pm1_x10);
    } else if (aq_streq(metric, "pm25")) {
        put_x10(b, (int32_t)r->pm25_x10);
    } else if (aq_streq(metric, "pm10")) {
        put_x10(b, (int32_t)r->pm10_x10);
    } else if (aq_streq(metric, "temp")) {
        put_x10(b, (int32_t)r->temp_x10);
    } else {
        put_x10(b, (int32_t)r->rh_x10);   /* "rh" - metric da duoc loc truoc */
    }
}

uint32_t aqh_query(const aq_hist_t *h, const char *metric, uint32_t now,
                   uint32_t hours, aq_buf_t *b)
{
    uint32_t n = 0U;
    if ((h != NULL) && (metric != NULL) && (b != NULL)) {
        uint32_t span = hours * 3600U;
        uint32_t from = (now > span) ? (now - span) : 0U;
        /* ban ghi cu nhat nam o (head - count) */
        uint32_t start = (h->head + AQH_CAP - h->count) % AQH_CAP;

        aq_buf_char(b, '[');
        for (uint32_t i = 0U; i < h->count; i++) {
            const aq_minute_t *r = &h->rec[(start + i) % AQH_CAP];
            if ((r->ts != 0U) && (r->ts >= from)) {
                if (n > 0U) {
                    aq_buf_char(b, ',');
                }
                aq_buf_char(b, '[');
                aq_buf_u32(b, r->ts, 1U);
                aq_buf_char(b, ',');
                put_metric(b, r, metric);
                aq_buf_char(b, ']');
                n++;
            }
        }
        aq_buf_char(b, ']');
    }
    return n;
}
