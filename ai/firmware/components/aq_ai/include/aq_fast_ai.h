#pragma once

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

enum { AQ_FAST_CHANNELS = 6, AQ_FAST_HISTORY = 80, AQ_FAST_SAMPLES = 12, AQ_FAST_CONFIRM_MINUTES = 3 };
typedef enum {
    AQ_FAST_BOOT, AQ_FAST_NORMAL, AQ_FAST_WATCH, AQ_FAST_CONFIRMED
} aq_fast_state_t;

typedef struct {
    float minutes[AQ_FAST_HISTORY][AQ_FAST_CHANNELS];
    float samples[AQ_FAST_SAMPLES][AQ_FAST_CHANNELS];
    uint64_t last_slot, last_minute_slot;
    uint8_t minute_head, minute_count, sample_head, sample_count;
    uint8_t hot_minutes, quiet_fast, quiet_minutes;
    aq_fast_state_t state;
    bool have_slot;
} aq_fast_ai_t;

typedef struct {
    uint64_t slot;
    const float *raw;
    const float *minute; /* Authoritative completed minute, if delivered on this slot. */
    bool raw_valid, minute_valid;
    float threshold;
} aq_fast_input_t;

typedef struct {
    aq_fast_state_t state;
    bool scored, minute_score, new_confirmation;
    float error, threshold, score_ratio;
} aq_fast_result_t;

typedef int (*aq_fast_score_fn)(const void *ctx, const float features[60], float *score);

void aq_fast_ai_init(aq_fast_ai_t *ai);
bool aq_fast_ai_seed(aq_fast_ai_t *ai, const float history[AQ_FAST_HISTORY][AQ_FAST_CHANNELS]);
bool aq_fast_ai_step(aq_fast_ai_t *ai, const aq_fast_input_t *input,
                     aq_fast_score_fn score, const void *ctx, aq_fast_result_t *out);
bool aq_fast_ai_step_guarded(aq_fast_ai_t *ai, const aq_fast_input_t *input,
                             aq_fast_score_fn score, const void *ctx, bool allow_confirmation,
                             aq_fast_result_t *out);
const char *aq_fast_state_name(aq_fast_state_t state);

#ifdef __cplusplus
}
#endif
