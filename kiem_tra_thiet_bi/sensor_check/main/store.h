#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef struct {
    float up;
    bool pms_ok;
    bool scd_ok;
    bool sht_ok;
    float pm1;
    float pm25;
    float pm10;
    float co2;
    float temp_scd;
    float rh_scd;
    float temp_sht;
    float rh_sht;
} store_sample_t;

typedef void (*store_emit_fn)(void *ctx, const char *s, size_t n);

void store_init(void);
void store_sample(const store_sample_t *s);
void store_mark(float up);
int store_run_min(void);

bool store_time_ok(void);
double store_epoch_now(void);
void store_set_time(double epoch);

void store_json_latest(store_emit_fn emit, void *ctx, const char *net_json);
bool store_json_history(store_emit_fn emit, void *ctx, const char *metric, int hours);
void store_json_forecast_history(store_emit_fn emit, void *ctx, int hours);
void store_json_ai_history(store_emit_fn emit, void *ctx, int hours);
