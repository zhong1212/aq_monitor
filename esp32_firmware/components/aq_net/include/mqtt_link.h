/*
 * mqtt_link.h - Phan chieu aq_bus ra broker MQTT trong LAN (tuy chon)
 * Khong co broker (CONFIG_AQ_MQTT_URI rong) -> thiet bi van chay du.
 */
#ifndef MQTT_LINK_H
#define MQTT_LINK_H

#include <stdbool.h>

void mqtt_link_start(void);
bool mqtt_link_connected(void);

#endif /* MQTT_LINK_H */
