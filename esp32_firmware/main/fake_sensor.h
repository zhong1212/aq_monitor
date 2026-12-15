/*
 * fake_sensor.h - Bo phat du lieu gia lap cho DEMO (CONFIG_AQ_FAKE_SENSOR)
 * Khong thuoc san pham: thay cho sensor_task/display_task/ai_task khi chua
 * lap cam bien. Dung chung cho ESP32 (task FreeRTOS) va host_demo (laptop).
 */
#ifndef FAKE_SENSOR_H
#define FAKE_SENSOR_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <time.h>

typedef void (*fake_pub_fn)(const char *topic, const char *json, uint8_t qos, bool retain);

/* Kich ban: "binh_thuong", "nau_an" (PM2.5 tang vot), "dong_nguoi" (CO2 tang). */
typedef struct {
    const char *scen;
    uint32_t    k;          /* so mau 5 s da phat */
    bool        alerted;
    double      pm25, co2, temp, rh;
} fake_state_t;

void fake_init(fake_state_t *s, const char *scen);
/* Phat 1 mau aq/sensor/raw; moi 'per_minute' mau phat them minute/state/forecast. */
void fake_step(fake_state_t *s, time_t now, uint32_t per_minute, fake_pub_fn pub);
void fake_iso(time_t t, char *out, size_t cap);

#ifdef ESP_PLATFORM
void fake_sensor_start(void);
#endif

#endif /* FAKE_SENSOR_H */
