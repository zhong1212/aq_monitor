#pragma once
#include "aq_features.h"
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
typedef struct {
  const uint8_t *anomaly_model,*rca_model;
  size_t anomaly_bytes,rca_bytes;
  bool reconstruction;
  int anomaly_output_dim;
  float anomaly_threshold;
  const float *rca_mean,*rca_std; /* 21 each, from versioned model config. */
  uint8_t supported_cause_mask;
  float min_cause_confidence;
} aq_models_t;
typedef struct {unsigned consecutive_hot;} aq_ai_state_t;
typedef struct {
  bool model_ok,is_anomaly;
  int error_code,cause_id; /* 0..6 same order as feature_names.json, 6=khong_ro. */
  float score,score_ratio,confidence;
  float evidence[21];
  float positive_energy;bool energy_valid;
} aq_ai_result_t;
/* Caller owns ring/timestamps/quality, OTA lock and output controls.
   Invoke once per valid minute. Reset state after a gap or quality failure.
   Fast threshold alerts run independently. Set force_rca for an active fast
   alert (or an explicitly labelled benchmark), not for every idle minute. */
int aq_ai_minute(const float ring[80][6],const aq_models_t *models,
                aq_ai_state_t *state,bool force_rca,aq_ai_result_t *result);
#ifdef __cplusplus
}
#endif
