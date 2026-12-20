#pragma once
#include <stdbool.h>
#include <stdint.h>

typedef struct {
    float pm1;
    float pm25;
    float pm10;
    float co2;
    float temp;
    float rh;
    bool pms_ok;
    bool scd_ok;
    bool sht_ok;
    bool warmup;
    bool mark;
    int alarm;
    uint32_t uptime_s;
    int phase;
    char net[24];
} ui_data_t;

void ui_draw(const ui_data_t *d);
int ui_level_pm25(float v);
int ui_level_pm10(float v);
int ui_level_co2(float v);
