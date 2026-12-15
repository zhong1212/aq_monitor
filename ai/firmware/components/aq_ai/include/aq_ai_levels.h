#pragma once
#include "aq_features.h"
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
enum {AQ_CONTEXT_NONE=0,AQ_CONTEXT_NOTICE=1,AQ_CONTEXT_HIGH=2};
enum {AQ_CONTEXT_SOURCE_NONE=0,AQ_CONTEXT_SOURCE_AE=1,AQ_CONTEXT_SOURCE_ENERGY=2};
typedef struct {
  float ae_notice,ae_high,energy_notice,energy_high,clear_ratio;
  unsigned notice_on_samples,high_on_samples,clear_samples;
  uint32_t stale_ms,gap_ms,generation;
  bool alarm_profile_approved; /* False for all current research profiles. */
} aq_ai_levels_config_t;
typedef struct {
  bool updated,ae_ok,energy_ok;float ae_score,energy_score;
  uint64_t source_ms;
} aq_context_observation_t;
typedef struct {
  bool have_source;uint64_t source_ms;uint32_t generation;
  unsigned notice_run,high_run,clear_run,high_clear_run;int level,source;float last_ratio;
} aq_ai_levels_state_t;
typedef struct {
  int level,source;bool notice,alarm_request,using_fallback,degraded;
  float score_ratio;
} aq_ai_levels_result_t;
AQ_EXPORT float aq_positive_energy(const float features[60]);
AQ_EXPORT void aq_ai_levels_reset(aq_ai_levels_state_t *state);
/* Context only. Caller handles independent hard thresholds/GPIO/bus.
   Unapproved profiles can show notices, never request an audible AI alarm.
   The caller selects room/device config; generation changes reset counters. */
AQ_EXPORT int aq_ai_levels_step(aq_ai_levels_state_t *state,const aq_ai_levels_config_t *cfg,
  const aq_context_observation_t *observation,uint64_t now_ms,aq_ai_levels_result_t *out);
#ifdef __cplusplus
}
#endif
