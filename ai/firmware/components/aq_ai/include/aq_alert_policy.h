#pragma once
#include "aq_features.h"
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
enum {AQ_FAULT_PMS=1,AQ_FAULT_SCD=2,AQ_FAULT_CLOCK=4};
typedef struct {
  aq_thresholds_t high; /* Supplied by team/profile; no medical defaults. */
  float pm25_hysteresis,pm10_hysteresis,co2_hysteresis,temp_hysteresis,rise_hysteresis;
  unsigned clear_samples;
  uint32_t max_rise_gap_ms,ai_timeout_ms;
} aq_alert_config_t;
typedef struct {
  float value[6];bool pms_ok,scd_ok;uint64_t monotonic_ms;
} aq_alert_sample_t;
typedef struct {
  bool updated,model_ok,anomaly_after_debounce;
  float score_ratio; /* Not a calibrated probability. */
  uint64_t source_monotonic_ms; /* Time of sensor minute, not queue receipt. */
} aq_alert_ai_t;
typedef struct {
  uint32_t latched;unsigned clear_count[5];
  bool have_time,previous_temp_valid,have_ai,ai_ok,ai_warning;
  uint64_t previous_ms,ai_ms;float previous_temp,ai_ratio;
} aq_alert_state_t;
typedef struct {
  uint32_t threshold_bits,sensor_fault_bits;
  bool safety_alert,context_warning,alert_active,ai_degraded;
  float ai_score_ratio;
} aq_alert_result_t;
AQ_EXPORT void aq_alert_reset(aq_alert_state_t *state);
/* Call for each sensor aggregate (e.g. 5 s); AI.updated only on a NEW minute
   result. This pure component publishes no messages and controls no GPIO.
   Invalid readings cannot clear a prior high alert. AE cannot veto thresholds. */
AQ_EXPORT int aq_alert_step(aq_alert_state_t *state,const aq_alert_config_t *cfg,
  const aq_alert_sample_t *sample,const aq_alert_ai_t *ai,aq_alert_result_t *out);
#ifdef __cplusplus
}
#endif
