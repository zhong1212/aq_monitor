#pragma once
#include "aq_features.h"
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
typedef struct {size_t count,next;uint64_t total_eligible,last_source_ms;bool have_source;} aq_score_calibration_t;
typedef struct {float notice,high;bool ready,approved;size_t samples;uint64_t eligible_minutes;} aq_calibration_proposal_t;
/* Caller owns chronological score buffer and scratch, preferably in PSRAM.
   Feed once per minute only in an explicitly approved normal-calibration period.
   No function in this component can alter hard limits or activate a profile. */
AQ_EXPORT void aq_score_calibration_reset(aq_score_calibration_t *state);
AQ_EXPORT int aq_score_calibration_observe(aq_score_calibration_t *state,float *buffer,size_t capacity,
  float score,uint64_t source_ms,bool normal_period_approved,bool sensors_ok,bool safety_alert);
AQ_EXPORT int aq_score_calibration_propose(const aq_score_calibration_t *state,const float *buffer,float *scratch,size_t capacity,
  size_t minimum_samples,float notice_quantile,float high_quantile,float lower_bound,float upper_bound,aq_calibration_proposal_t *out);
#ifdef __cplusplus
}
#endif
