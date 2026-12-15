/*
 * main.c - AirGuard-E9 tren ESP32-S3 (MISRA C:2012)
 *
 * Phan cua khoi truyen tin + giam sat:
 *   aq_bus (pub/sub noi bo) -> web_server (dashboard + REST + WS)
 *                           -> mqtt_link (broker LAN, tuy chon)
 *                           -> luu lich su 24 h (RAM) + profile (NVS)
 * sensor_task / display_task / ai_task / ota_task do cac ban khac viet,
 * chi can goi aq_bus_publish() voi topic trong aq_topics.h.
 */
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include "aq_api.h"
#include "aq_buf.h"
#include "aq_bus.h"
#include "aq_clock.h"
#include "aq_log.h"
#include "aq_topics.h"
#include "esp_attr.h"
#include "esp_err.h"
#include "esp_ota_ops.h"
#include "fake_sensor.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "mqtt_link.h"
#include "nvs.h"
#include "nvs_flash.h"
#include "sdkconfig.h"
#include "web_server.h"
#include "wifi_sta.h"

#define PROFILE_MAX 160U

/* Diem vao do ESP-IDF goi (khai bao truoc dinh nghia - Rule 8.4). */
void app_main(void);

static TaskHandle_t s_nvs_task = NULL;
static char         s_profile_json[PROFILE_MAX];   /* ban retain moi nhat can ghi NVS */
static portMUX_TYPE s_main_mux;                     /* khoi tao trong app_main */

/* Sink: profile doi -> chep lai, bao task NVS ghi (ghi flash cham, khong lam
 * trong luc giu khoa bus). */
static void profile_sink(void *ctx, const char *topic, const char *payload,
                         size_t len, uint8_t qos, bool retain)
{
    (void)ctx;
    (void)qos;
    (void)retain;
    if (aq_streq(topic, AQ_TOPIC_PROFILE) && (len < PROFILE_MAX)) {
        taskENTER_CRITICAL(&s_main_mux);
        (void)memcpy(s_profile_json, payload, len);
        s_profile_json[len] = '\0';
        taskEXIT_CRITICAL(&s_main_mux);
        (void)xTaskNotifyGive(s_nvs_task);
    }
}

static void nvs_task(void *arg)
{
    char copy[PROFILE_MAX];
    (void)arg;
    for (;;) {
        nvs_handle_t h;
        (void)ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
        taskENTER_CRITICAL(&s_main_mux);
        (void)memcpy(copy, s_profile_json, sizeof(copy));
        taskEXIT_CRITICAL(&s_main_mux);
        if (nvs_open("aq", NVS_READWRITE, &h) == ESP_OK) {
            (void)nvs_set_str(h, "profile", copy);
            (void)nvs_commit(h);
            nvs_close(h);
            aq_log_info("main", "luu profile vao NVS");
        }
    }
}

/* Khoi dong: doc profile da luu -> publish retain len bus (web, OLED doc duoc ngay). */
static void restore_profile(void)
{
    nvs_handle_t h;
    char         buf[PROFILE_MAX];
    size_t       n = sizeof(buf);
    if (nvs_open("aq", NVS_READONLY, &h) == ESP_OK) {
        if (nvs_get_str(h, "profile", buf, &n) == ESP_OK) {
            (void)aq_bus_publish_str(AQBUS_SRC_LOCAL, AQ_TOPIC_PROFILE, buf, (uint8_t)AQ_QOS_PROFILE, true);
        }
        nvs_close(h);
    }
}

/* cppcheck-suppress misra-c2012-8.7 ; DEV-11: diem vao, do ESP-IDF (esp_system) goi */
void app_main(void)
{
    EXT_RAM_BSS_ATTR static aq_hist_t s_hist;   /* 1440 x 16 B = 23 KB trong PSRAM */
    static aq_events_t s_events;
    static aq_api_t    s_api;
    esp_err_t rc = nvs_flash_init();

    if ((rc == ESP_ERR_NVS_NO_FREE_PAGES) || (rc == ESP_ERR_NVS_NEW_VERSION_FOUND)) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        rc = nvs_flash_init();
    }
    ESP_ERROR_CHECK(rc);

    portMUX_INITIALIZE(&s_main_mux);
    aq_bus_init();
    aqh_init(&s_hist);
    aqe_init(&s_events);
    s_api.bus = aq_bus_lock();       /* chi lay con tro, khoa duoc tha ngay */
    aq_bus_unlock();
    s_api.hist = &s_hist;
    s_api.events = &s_events;
    s_api.now = aq_clock_now_s;      /* chua SNTP -> 0: khong ghi lich su */

    (void)xTaskCreate(nvs_task, "nvs_store", 3072U, NULL, 3U, &s_nvs_task);
    (void)aq_bus_add_sink(AQBUS_SRC_STORE, aq_api_sink, &s_api);
    restore_profile();                                  /* truoc khi gan sink NVS */
    (void)aq_bus_add_sink(AQBUS_SRC_NVS, profile_sink, NULL);

    wifi_sta_start();
    web_server_start(&s_api);
    mqtt_link_start();
    (void)aq_bus_publish_str(AQBUS_SRC_LOCAL, AQ_TOPIC_SYS_DEVICE, "{\"status\":\"online\"}",
                             (uint8_t)AQ_QOS_SYS, true);

#ifdef CONFIG_AQ_FAKE_SENSOR
    fake_sensor_start();
#endif
    /* Da khoi dong den day -> danh dau ban firmware nay tot, huy rollback. */
    (void)esp_ota_mark_app_valid_cancel_rollback();
    aq_log_info("main", "AirGuard-E9 san sang");
}
