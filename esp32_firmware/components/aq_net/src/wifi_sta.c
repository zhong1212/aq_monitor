/*
 * wifi_sta.c - Ket noi Wi-Fi, tu noi lai voi backoff 1 -> 30 s,
 * dong bo gio SNTP, quang ba mDNS "airguard.local" (MISRA C:2012).
 * Mat Wi-Fi: cam bien, OLED, coi van chay (khong phu thuoc mang).
 * Gio luu o UTC; khi hien thi cong co dinh +07:00 (aq_buf_iso_vn) nen khong
 * can bien moi truong TZ (setenv/tzset la POSIX, khong thuoc C chuan).
 */
#include "wifi_sta.h"
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include "aq_log.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "esp_netif_sntp.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/timers.h"
#include "mdns.h"
#include "sdkconfig.h"

#define BACKOFF_MIN_MS 1000U
#define BACKOFF_MAX_MS 30000U

static TimerHandle_t s_retry = NULL;

static TickType_t ms_to_ticks(uint32_t ms)
{
    const uint32_t ms_per_tick = 1000U / (uint32_t)configTICK_RATE_HZ;
    return (TickType_t)(ms / ms_per_tick);
}

/* Chep chuoi cau hinh vao mang byte co dinh cua ESP-IDF, luon ket thuc 0. */
static void copy_cfg(uint8_t *dst, size_t cap, const char *src)
{
    size_t i = 0U;
    while (((i + 1U) < cap) && (src[i] != '\0')) {
        dst[i] = (uint8_t)src[i];
        i++;
    }
    while (i < cap) {
        dst[i] = 0U;
        i++;
    }
}

static void retry_cb(TimerHandle_t t)
{
    (void)t;
    (void)esp_wifi_connect();
}

static void on_wifi(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    static uint32_t s_backoff_ms = BACKOFF_MIN_MS;
    (void)arg;
    (void)data;
    if ((base == WIFI_EVENT) && (id == (int32_t)WIFI_EVENT_STA_START)) {
        (void)esp_wifi_connect();
    } else if ((base == WIFI_EVENT) && (id == (int32_t)WIFI_EVENT_STA_DISCONNECTED)) {
        aq_log_warn_u32("wifi", "mat Wi-Fi, thu lai sau (ms)", s_backoff_ms);
        (void)xTimerChangePeriod(s_retry, ms_to_ticks(s_backoff_ms), (TickType_t)0U);
        s_backoff_ms = (s_backoff_ms >= (BACKOFF_MAX_MS / 2U)) ? BACKOFF_MAX_MS : (s_backoff_ms * 2U);
    } else if ((base == IP_EVENT) && (id == (int32_t)IP_EVENT_STA_GOT_IP)) {
        s_backoff_ms = BACKOFF_MIN_MS;
        aq_log_info("wifi", "co IP");
    } else {
        /* su kien khac: bo qua */
    }
}

void wifi_sta_start(void)
{
    /* cppcheck-suppress misra-c2012-19.2 ; DEV-10: wifi_config_t la union cua API ESP-IDF */
    wifi_config_t wc;

    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    (void)esp_netif_create_default_wifi_sta();
    /* cppcheck-suppress [misra-c2012-10.1, misra-c2012-10.4] ; DEV-09: macro cau hinh mac dinh ESP-IDF */
    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init));
    s_retry = xTimerCreate("wifi_retry", ms_to_ticks(BACKOFF_MIN_MS), pdFALSE, NULL, retry_cb);
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, on_wifi, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, (int32_t)IP_EVENT_STA_GOT_IP, on_wifi, NULL));

    /* wifi_config_t la union cua ESP-IDF (DEV-10, Rule 19.2): xoa toan bo bang
     * memset (ca nhanh lon nhat) roi chi dung nhanh .sta. */
    (void)memset(&wc, 0, sizeof(wc));
    copy_cfg(wc.sta.ssid, sizeof(wc.sta.ssid), CONFIG_AQ_WIFI_SSID);
    copy_cfg(wc.sta.password, sizeof(wc.sta.password), CONFIG_AQ_WIFI_PASS);
    wc.sta.threshold.authmode = WIFI_AUTH_WPA2_PSK;

    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wc));
    ESP_ERROR_CHECK(esp_wifi_start());

    esp_sntp_config_t sc = ESP_NETIF_SNTP_DEFAULT_CONFIG("pool.ntp.org");
    (void)esp_netif_sntp_init(&sc);

    if (mdns_init() == ESP_OK) {
        (void)mdns_hostname_set("airguard");
        (void)mdns_service_add(NULL, "_http", "_tcp", 80U, NULL, 0U);
    }
}
