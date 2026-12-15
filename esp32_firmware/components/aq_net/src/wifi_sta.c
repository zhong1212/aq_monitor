/*
 * wifi_sta.c - Ket noi Wi-Fi, tu noi lai voi backoff 1 -> 30 s,
 * dong bo gio SNTP, quang ba mDNS "airguard.local".
 * Mat Wi-Fi: cam bien, OLED, coi van chay (khong phu thuoc mang).
 */
#include "wifi_sta.h"
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_netif_sntp.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/timers.h"
#include "mdns.h"
#include "sdkconfig.h"

static const char   *TAG = "wifi";
static volatile bool s_up = false;
static uint32_t      s_backoff_ms = 1000U;
static TimerHandle_t s_retry = NULL;

bool wifi_sta_up(void)
{
    return s_up;
}

static void retry_cb(TimerHandle_t t)
{
    (void)t;
    (void)esp_wifi_connect();
}

static void on_wifi(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    (void)arg;
    (void)data;
    if ((base == WIFI_EVENT) && (id == WIFI_EVENT_STA_START)) {
        (void)esp_wifi_connect();
    } else if ((base == WIFI_EVENT) && (id == WIFI_EVENT_STA_DISCONNECTED)) {
        s_up = false;
        ESP_LOGW(TAG, "mat Wi-Fi, thu lai sau %u ms", (unsigned)s_backoff_ms);
        (void)xTimerChangePeriod(s_retry, pdMS_TO_TICKS(s_backoff_ms), 0);
        s_backoff_ms = (s_backoff_ms >= 15000U) ? 30000U : (s_backoff_ms * 2U);
    } else if ((base == IP_EVENT) && (id == IP_EVENT_STA_GOT_IP)) {
        s_up = true;
        s_backoff_ms = 1000U;
        ESP_LOGI(TAG, "co IP");
    } else {
        /* su kien khac */
    }
}

void wifi_sta_start(void)
{
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    (void)esp_netif_create_default_wifi_sta();
    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init));
    s_retry = xTimerCreate("wifi_retry", pdMS_TO_TICKS(1000), pdFALSE, NULL, retry_cb);
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, on_wifi, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, on_wifi, NULL));

    wifi_config_t wc = { 0 };
    (void)strncpy((char *)wc.sta.ssid, CONFIG_AQ_WIFI_SSID, sizeof(wc.sta.ssid) - 1U);
    (void)strncpy((char *)wc.sta.password, CONFIG_AQ_WIFI_PASS, sizeof(wc.sta.password) - 1U);
    wc.sta.threshold.authmode = WIFI_AUTH_WPA2_PSK;
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wc));
    ESP_ERROR_CHECK(esp_wifi_start());

    /* Gio Viet Nam, SNTP tu pool (thay cho RTC cua Pi o ban cu). */
    setenv("TZ", "ICT-7", 1);
    tzset();
    esp_sntp_config_t sc = ESP_NETIF_SNTP_DEFAULT_CONFIG("pool.ntp.org");
    (void)esp_netif_sntp_init(&sc);

    if (mdns_init() == ESP_OK) {
        (void)mdns_hostname_set("airguard");
        (void)mdns_service_add(NULL, "_http", "_tcp", 80, NULL, 0);
    }
}
