#pragma once
#include <stdint.h>
#include <stdbool.h>
#ifdef _WIN32
#define AQ_EXPORT __declspec(dllexport)
#else
#define AQ_EXPORT
#endif
#ifdef __cplusplus
extern "C" {
#endif
/* Fixed order: pm1, pm25, pm10, co2, temp, rh. ring[0] is oldest. */
AQ_EXPORT bool aq_features_ae(const float ring[80][6], float out[60]);
AQ_EXPORT bool aq_features_rca(const float ring[80][6], float out[21]);
enum {AQ_PM25=1, AQ_PM10=2, AQ_CO2=4, AQ_TEMP=8, AQ_TEMP_RISE=16};
typedef struct {float pm25_high,pm10_high,co2_high,temp_high,temp_rise_per_min;} aq_thresholds_t;
/* Sensor owner supplies validity; this function does not read or control hardware. */
AQ_EXPORT uint32_t aq_fast_check(const float now[6], bool pms_ok, bool scd_ok,
  float previous_temp,float elapsed_seconds,const aq_thresholds_t *cfg);
#ifdef __cplusplus
}
#endif
