#include "aq_fast_ai.h"
#include "aq_features.h"

#include <math.h>
#include <string.h>

static bool finite_sample(const float *sample)
{
    if (sample == NULL) return false;
    for (unsigned i = 0; i < AQ_FAST_CHANNELS; ++i) {
        if (!isfinite(sample[i])) return false;
    }
    return true;
}

static void reset_detection(aq_fast_ai_t *ai)
{
    ai->state = AQ_FAST_BOOT;
    ai->hot_minutes = 0;
    ai->quiet_fast = 0;
    ai->quiet_minutes = 0;
}

void aq_fast_ai_init(aq_fast_ai_t *ai)
{
    memset(ai, 0, sizeof(*ai));
}

bool aq_fast_ai_seed(aq_fast_ai_t *ai, const float history[AQ_FAST_HISTORY][AQ_FAST_CHANNELS])
{
    if (ai == NULL || history == NULL) return false;
    for (unsigned row = 0; row < AQ_FAST_HISTORY; ++row) {
        if (!finite_sample(history[row])) return false;
    }
    aq_fast_ai_init(ai);
    memcpy(ai->minutes, history, sizeof(ai->minutes));
    ai->minute_count = AQ_FAST_HISTORY;
    return true;
}

static void push_raw(aq_fast_ai_t *ai, const float *sample)
{
    memcpy(ai->samples[ai->sample_head], sample, sizeof(ai->samples[0]));
    ai->sample_head = (ai->sample_head + 1U) % AQ_FAST_SAMPLES;
    if (ai->sample_count < AQ_FAST_SAMPLES) ++ai->sample_count;
}

static void push_minute(aq_fast_ai_t *ai, const aq_fast_input_t *input)
{
    if (ai->minute_count && input->slot - ai->last_minute_slot != AQ_FAST_SAMPLES) {
        ai->minute_count = 0;
        reset_detection(ai);
    }
    ai->last_minute_slot = input->slot;
    if (!input->minute_valid || !finite_sample(input->minute)) {
        ai->minute_count = 0;
        reset_detection(ai);
        return;
    }
    memcpy(ai->minutes[ai->minute_head], input->minute, sizeof(ai->minutes[0]));
    ai->minute_head = (ai->minute_head + 1U) % AQ_FAST_HISTORY;
    if (ai->minute_count < AQ_FAST_HISTORY) ++ai->minute_count;
}

static bool build_features(const aq_fast_ai_t *ai, bool minute, float out[60])
{
    float history[AQ_FAST_HISTORY][AQ_FAST_CHANNELS];
    const unsigned count = minute ? AQ_FAST_HISTORY : AQ_FAST_HISTORY - 1U;
    const unsigned offset = AQ_FAST_HISTORY - count;
    for (unsigned row = 0; row < count; ++row) {
        const unsigned index = (ai->minute_head + offset + row) % AQ_FAST_HISTORY;
        memcpy(history[row], ai->minutes[index], sizeof(history[row]));
    }
    if (!minute) {
        for (unsigned channel = 0; channel < AQ_FAST_CHANNELS; ++channel) {
            double sum = 0.0;
            for (unsigned row = 0; row < AQ_FAST_SAMPLES; ++row) sum += ai->samples[row][channel];
            history[AQ_FAST_HISTORY - 1][channel] = (float)(sum / AQ_FAST_SAMPLES);
        }
    }
    return aq_features_ae(history, out);
}

static void update_state(aq_fast_ai_t *ai, aq_fast_result_t *result, bool allow_confirmation)
{
    const bool high = result->error > result->threshold;
    const bool low = result->error < 0.8f * result->threshold;
    if (ai->state == AQ_FAST_BOOT) ai->state = AQ_FAST_NORMAL;
    if (ai->state == AQ_FAST_CONFIRMED) {
        if (result->minute_score) ai->quiet_minutes = low ? ai->quiet_minutes + 1U : 0U;
        if (ai->quiet_minutes >= 2U) {
            ai->state = AQ_FAST_NORMAL;
            ai->quiet_minutes = 0;
        }
        return;
    }

    if (!allow_confirmation) ai->hot_minutes = 0;
    else if (result->minute_score) ai->hot_minutes = high ? ai->hot_minutes + 1U : 0U;
    if (high && ai->state == AQ_FAST_NORMAL) {
        ai->state = AQ_FAST_WATCH;
        ai->quiet_fast = 0;
    }
    if (ai->state == AQ_FAST_WATCH) {
        ai->quiet_fast = low ? ai->quiet_fast + 1U : 0U;
        if (ai->quiet_fast >= 2U) {
            ai->state = AQ_FAST_NORMAL;
            ai->quiet_fast = 0;
        }
        if (ai->hot_minutes >= AQ_FAST_CONFIRM_MINUTES) {
            ai->state = AQ_FAST_CONFIRMED;
            ai->hot_minutes = 0;
            ai->quiet_minutes = 0;
            result->new_confirmation = true;
        }
    }
}

bool aq_fast_ai_step(aq_fast_ai_t *ai, const aq_fast_input_t *input,
                     aq_fast_score_fn score, const void *ctx, aq_fast_result_t *out)
{
    return aq_fast_ai_step_guarded(ai, input, score, ctx, true, out);
}

bool aq_fast_ai_step_guarded(aq_fast_ai_t *ai, const aq_fast_input_t *input,
                             aq_fast_score_fn score, const void *ctx, bool allow_confirmation,
                             aq_fast_result_t *out)
{
    if (ai == NULL || input == NULL || score == NULL || out == NULL) return false;
    if (ai->have_slot && input->slot <= ai->last_slot) return false;
    if (ai->have_slot && input->slot - ai->last_slot != 1U) {
        ai->sample_count = 0;
        reset_detection(ai);
    }
    ai->have_slot = true;
    ai->last_slot = input->slot;

    const bool minute = input->slot % AQ_FAST_SAMPLES == 0U;
    if (minute) push_minute(ai, input);
    *out = (aq_fast_result_t){ .state = AQ_FAST_BOOT, .threshold = input->threshold };
    if (!input->raw_valid || !finite_sample(input->raw)) {
        ai->sample_count = 0;
        reset_detection(ai);
        return true;
    }
    push_raw(ai, input->raw);
    if (ai->sample_count < AQ_FAST_SAMPLES || ai->minute_count < AQ_FAST_HISTORY ||
        !isfinite(input->threshold) || input->threshold <= 0.0f) {
        reset_detection(ai);
        return true;
    }
    float features[60], error;
    if (!build_features(ai, minute, features) || score(ctx, features, &error) != 0 ||
        !isfinite(error) || error < 0.0f || !isfinite(error / input->threshold)) {
        reset_detection(ai);
        return true;
    }
    out->scored = true;
    out->minute_score = minute;
    out->error = error;
    out->score_ratio = error / input->threshold;
    update_state(ai, out, allow_confirmation);
    out->state = ai->state;
    return true;
}

const char *aq_fast_state_name(aq_fast_state_t state)
{
    switch (state) {
    case AQ_FAST_NORMAL: return "BINH_THUONG";
    case AQ_FAST_WATCH: return "THEO_DOI";
    case AQ_FAST_CONFIRMED: return "XAC_NHAN";
    default: return "KHOI_DONG";
    }
}
