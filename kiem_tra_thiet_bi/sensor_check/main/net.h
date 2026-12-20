#pragma once
#include <stdbool.h>
#include <stddef.h>

#define NET_AP_SSID "AirGuard-E9"
#define NET_AP_PASS "airguard9"
#define NET_AP_IP "192.168.4.1"

void net_init(void);
bool net_save(const char *ssid, const char *pass);
void net_forget(void);
bool net_sta_connected(void);
bool net_sta_configured(void);
void net_sta_ip(char *buf, size_t n);
void net_lcd_text(int phase, char *buf, size_t n);
int net_json(char *buf, size_t n);
int net_scan_json(char *buf, size_t n);
