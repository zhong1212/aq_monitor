/*
 * aq_bus.c - Boc aq_bus_core bang mutex FreeRTOS
 */
#include "aq_bus.h"
#include "aq_buf.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"

static aqbus_core_t      s_core;        /* ~8.5 KB, nam trong .bss */
static SemaphoreHandle_t s_mtx = NULL;

void aq_bus_init(void)
{
    static StaticSemaphore_t mtx_buf;    /* mutex tinh: khong malloc (Rule 21.3) */
    aqbus_core_init(&s_core);
    s_mtx = xSemaphoreCreateMutexStatic(&mtx_buf);
}

bool aq_bus_add_sink(uint32_t id, aqbus_sink_fn fn, void *ctx)
{
    (void)xSemaphoreTake(s_mtx, portMAX_DELAY);
    bool ok = aqbus_core_add_sink(&s_core, id, fn, ctx);
    (void)xSemaphoreGive(s_mtx);
    return ok;
}

aqbus_rc_t aq_bus_publish(uint32_t src, const char *topic, const char *payload,
                          size_t len, uint8_t qos, bool retain)
{
    (void)xSemaphoreTake(s_mtx, portMAX_DELAY);
    aqbus_rc_t rc = aqbus_core_publish(&s_core, src, topic, payload, len, qos, retain);
    (void)xSemaphoreGive(s_mtx);
    return rc;
}

aqbus_rc_t aq_bus_publish_str(uint32_t src, const char *topic, const char *s,
                              uint8_t qos, bool retain)
{
    return aq_bus_publish(src, topic, s, aq_strnlen(s, AQBUS_MAX_PAYLOAD + 1U), qos, retain);
}

aqbus_core_t *aq_bus_lock(void)
{
    (void)xSemaphoreTake(s_mtx, portMAX_DELAY);
    return &s_core;
}

void aq_bus_unlock(void)
{
    (void)xSemaphoreGive(s_mtx);
}
