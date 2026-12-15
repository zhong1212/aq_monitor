/*
 * aq_bus.h - Bus noi bo ban chay that tren ESP32 (FreeRTOS mutex + aq_bus_core)
 *
 * Moi task goi aq_bus_publish(); cac sink (web_server, mqtt_link, luu lich su,
 * luu NVS) duoc goi ngay trong luc giu khoa -> sink PHAI ngan, khong block.
 */
#ifndef AQ_BUS_H
#define AQ_BUS_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "aq_bus_core.h"

void       aq_bus_init(void);
bool       aq_bus_add_sink(uint32_t id, aqbus_sink_fn fn, void *ctx);
aqbus_rc_t aq_bus_publish(uint32_t src, const char *topic, const char *payload,
                          size_t len, uint8_t qos, bool retain);
/* Publish chuoi ket thuc '\0'. */
aqbus_rc_t aq_bus_publish_str(uint32_t src, const char *topic, const char *s,
                              uint8_t qos, bool retain);

/* Khoa de doc truc tiep aqbus_core_t (aq_api_get, snapshot WS). */
aqbus_core_t *aq_bus_lock(void);
void          aq_bus_unlock(void);

#endif /* AQ_BUS_H */
