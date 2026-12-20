#pragma once
#include <stdbool.h>

#define AQF_RING 80

bool aq_forecast_features(const float ring[AQF_RING][6], int hour, int minute, int dow, float feat[45]);
bool aq_forecast_predict(const float ring[AQF_RING][6], int hour, int minute, int dow, float out[4]);
