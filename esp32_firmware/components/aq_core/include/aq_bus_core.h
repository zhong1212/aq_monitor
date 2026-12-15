/*
 * aq_bus_core.h - Bus noi bo cua firmware AirGuard-E9 (phan logic thuan C)
 *
 * ESP32-S3 khong chay duoc Mosquitto, nen cac task trong firmware trao doi
 * qua "aq_bus": cung bo topic aq_topics.h, cung y nghia QoS/retain, nhung
 * nam ngay trong RAM. File nay KHONG goi FreeRTOS/ESP-IDF -> kiem thu duoc
 * tren laptop (host_test/). Ban chay that (aq_bus.c) boc them mutex.
 *
 * Quy tac:
 *  - Moi topic giu ban tin moi nhat (bo dem tinh) -> /api/latest va snapshot
 *    WebSocket doc tu day. Topic co retain=true dong vai tro "retained".
 *  - Moi ban tin duoc phat cho moi sink, TRU sink da gui no (src_id), de
 *    tin tu broker khong bi gui nguoc lai broker.
 *  - Topic da tung retain + noi dung trung ban dang giu -> AQBUS_UNCHANGED,
 *    khong phat lai (khong gui trung xuong WS, khong ghi lai NVS). Xet theo
 *    topic, KHONG theo co retain cua ban tin den (broker doi lai voi retain=0).
 *  - Khong cap phat dong (MISRA C:2012 Rule 21.3).
 */
#ifndef AQ_BUS_CORE_H
#define AQ_BUS_CORE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "aq_validate.h"

#define AQBUS_MAX_TOPICS   16U
#define AQBUS_MAX_PAYLOAD  512U   /* JSON lon nhat cua mot topic (byte)   */
#define AQBUS_MAX_SINKS    5U   /* WS, MQTT, STORE, NVS + 1 du phong */

/* Nguon / dich cua ban tin. Moi sink dang ky voi id rieng. */
#define AQBUS_SRC_LOCAL  0U   /* cac task trong firmware                 */
#define AQBUS_SRC_WEB    1U   /* REST POST tu trinh duyet (khong co sink  */
                              /* cung id -> moi trinh duyet deu nhan lai) */
#define AQBUS_SRC_MQTT   2U   /* tin nhan tu broker trong LAN            */
#define AQBUS_SRC_STORE  3U   /* bo ghi lich su / su kien                */
#define AQBUS_SRC_WS     4U   /* sink day xuong WebSocket                */
#define AQBUS_SRC_NVS    5U   /* sink luu profile vao NVS                */

typedef enum {
    AQBUS_OK = 0,
    AQBUS_UNCHANGED,     /* retain trung ban cu: da bo qua                 */
    AQBUS_EBADTOPIC,     /* topic sai dinh dang (aqv_topic_ok)             */
    AQBUS_ETOOBIG,       /* payload > AQBUS_MAX_PAYLOAD                    */
    AQBUS_EFULL          /* het cho cho topic moi                          */
} aqbus_rc_t;

/* Sink: ham nhan ban tin. Goi khi dang giu khoa cua bus -> PHAI ngan,
 * khong cho (chi chep vao hang doi roi tra ve). */
typedef void (*aqbus_sink_fn)(void *ctx, const char *topic, const char *payload,
                              size_t len, uint8_t qos, bool retain);

typedef struct {
    char   topic[AQV_TOPIC_MAX];
    char   payload[AQBUS_MAX_PAYLOAD + 1U];
    size_t len;
    bool   retain;
} aqbus_slot_t;

typedef struct {
    aqbus_sink_fn fn;
    void         *ctx;
    uint32_t      id;
} aqbus_sink_t;

typedef struct {
    aqbus_slot_t slot[AQBUS_MAX_TOPICS];
    uint32_t     n_slot;
    aqbus_sink_t sink[AQBUS_MAX_SINKS];
    uint32_t     n_sink;
    uint32_t     n_pub;     /* so ban tin da phat                       */
    uint32_t     n_drop;    /* bi tu choi (topic sai, qua lon, het cho) */
    uint32_t     n_dup;     /* retain trung, da bo qua                  */
} aqbus_core_t;

void       aqbus_core_init(aqbus_core_t *bus);
bool       aqbus_core_add_sink(aqbus_core_t *bus, uint32_t id, aqbus_sink_fn fn, void *ctx);
aqbus_rc_t aqbus_core_publish(aqbus_core_t *bus, uint32_t src_id, const char *topic,
                              const char *payload, size_t len, uint8_t qos, bool retain);

/* Lay ban moi nhat cua topic. Tra ve NULL neu chua co. */
const aqbus_slot_t *aqbus_core_find(const aqbus_core_t *bus, const char *topic);

#endif /* AQ_BUS_CORE_H */
