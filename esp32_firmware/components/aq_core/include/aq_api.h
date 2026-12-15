/*
 * aq_api.h - Logic cac duong REST cua web_server (MISRA C:2012)
 *
 * Tach khoi esp_http_server: ham nhan (duong dan, query/body) va ghi JSON
 * tra loi vao aq_buf_t, tra ve ma HTTP. Nho vay:
 *   - web_server.c (ESP-IDF) va host_demo (laptop) dung CHUNG mot code;
 *   - kiem thu don vi duoc tren laptop (host_test/test_core.c).
 * Nguoi goi PHAI giu khoa cua aq_bus khi goi aq_api_get/aq_api_post/aq_api_sink
 * (cac ham nay doc/ghi aqbus_core_t truc tiep).
 */
#ifndef AQ_API_H
#define AQ_API_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "aq_buf.h"
#include "aq_bus_core.h"
#include "hist_ring.h"

#define AQE_CAP 16U    /* giu 16 su kien bat thuong gan nhat */

typedef struct {
    uint32_t id;
    int8_t   fb;       /* -1 chua danh gia, 0 sai, 1 dung */
    size_t   len;
    char     payload[AQBUS_MAX_PAYLOAD + 1U];
} aq_event_t;

typedef struct {
    aq_event_t ev[AQE_CAP];
    uint32_t   head;
    uint32_t   count;
    uint32_t   next_id;
} aq_events_t;

typedef struct {
    aqbus_core_t *bus;
    aq_hist_t    *hist;
    aq_events_t  *events;
    uint32_t    (*now)(void);     /* Unix time (s); 0 neu chua co SNTP   */
    uint32_t      uptime_s;       /* lop nen tang cap nhat truoc khi goi */
    bool          broker_up;
    uint32_t      ws_clients;
    uint32_t      ws_dropped;
} aq_api_t;

void aqe_init(aq_events_t *e);

/* Sink dang ky vao bus (id AQBUS_SRC_STORE): luu aq/sensor/minute vao
 * hist_ring va aq/anomaly vao danh sach su kien. ctx = aq_api_t*. */
void aq_api_sink(void *ctx, const char *topic, const char *payload,
                 size_t len, uint8_t qos, bool retain);

/* Tra ve ma HTTP (200, 400, 404, 500). out chua than JSON. */
uint32_t aq_api_get(const aq_api_t *a, const char *path, const char *query, aq_buf_t *out);
uint32_t aq_api_post(aq_api_t *a, const char *path, const char *body, size_t len, aq_buf_t *out);

/* Lay gia tri tham so 'key' trong query "a=1&b=2" vao out[cap]. */
bool aq_query_get(const char *query, const char *key, char *out, size_t cap);

#endif /* AQ_API_H */
