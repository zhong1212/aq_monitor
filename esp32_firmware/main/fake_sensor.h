/*
 * fake_sensor.h - Bo phat du lieu gia lap cho DEMO (CONFIG_AQ_FAKE_SENSOR)
 * Khong thuoc san pham: thay cho sensor_task/display_task/ai_task khi chua
 * lap cam bien. Dung chung cho ESP32 (task FreeRTOS) va host_demo (laptop).
 * MISRA C:2012: chi so nguyen (gia tri x100), khong <stdio.h>, khong <time.h>.
 */
#ifndef FAKE_SENSOR_H
#define FAKE_SENSOR_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef void (*fake_pub_fn)(const char *topic, const char *json, uint8_t qos, bool retain);

/* Kich ban: binh thuong, nau an (PM2.5 tang vot), dong nguoi (CO2 tang). */
typedef enum {
    FAKE_SCEN_NORMAL = 0,
    FAKE_SCEN_COOKING,
    FAKE_SCEN_CROWD
} fake_scen_t;

typedef struct {
    fake_scen_t scen;
    uint32_t    k;           /* so mau 5 s da phat */
    bool        alerted;
    int32_t     pm25_c;      /* ug/m3 x 100 */
    int32_t     co2_c;       /* ppm   x 100 */
    int32_t     temp_c;      /* do C  x 100 */
    int32_t     rh_c;        /* %RH   x 100 */
} fake_state_t;

/* scen: "binh_thuong" | "nau_an" | "dong_nguoi" (chuoi khac -> binh thuong). */
void fake_init(fake_state_t *s, const char *scen);
/* Phat 1 mau aq/sensor/raw; moi 'per_minute' mau phat them minute/state/forecast.
 * now_s: thoi diem Unix (giay, UTC). */
void fake_step(fake_state_t *s, uint32_t now_s, uint32_t per_minute, fake_pub_fn pub);

#ifdef ESP_PLATFORM
void fake_sensor_start(void);
#endif

#endif /* FAKE_SENSOR_H */
