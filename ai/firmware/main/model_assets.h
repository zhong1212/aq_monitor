#pragma once
#include <stdint.h>
#include <stddef.h>
extern const uint8_t anomaly_model[];
extern const int8_t anomaly_smoke_input[];
extern const int8_t anomaly_smoke_output[];
extern const size_t anomaly_model_len;
#define ANOMALY_OUTPUT_DIM 60
extern const float golden_raw_ring[80][6];
