/* wifi_sta.h - Wi-Fi STA + SNTP + mDNS (airguard.local) */
#ifndef WIFI_STA_H
#define WIFI_STA_H
#include <stdbool.h>
void wifi_sta_start(void);
bool wifi_sta_up(void);
#endif
