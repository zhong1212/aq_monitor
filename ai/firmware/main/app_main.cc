#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include "aq_alert_policy.h"
#include "aq_features.h"
#include "aq_infer.h"
#include "aq_runtime.h"
#include "model_assets.h"
#include "model_config.h"

#include <algorithm>
#include <cinttypes>
#include <cstdlib>
#include <cstring>

static const char *TAG = "AI_E9";
static_assert(AQ_AI_CADENCE_MS * AQ_FAST_SAMPLES == 60000);
static_assert(AQ_AI_CONFIRM_MINUTES == AQ_FAST_CONFIRM_MINUTES);

static bool benchmark_autoencoder()
{
    int8_t output[ANOMALY_OUTPUT_DIM];
    const size_t before = heap_caps_get_free_size(MALLOC_CAP_INTERNAL);
    const int64_t start = esp_timer_get_time();
    const int status = aq_model_load(anomaly_model, anomaly_model_len);
    const int64_t load_us = esp_timer_get_time() - start;
    if (status) {
        ESP_LOGE(TAG, "Autoencoder load_failed=%d", status);
        return false;
    }

    int max_error = 0;
    for (unsigned i = 0; i < 20; ++i) {
        if (aq_model_invoke(anomaly_smoke_input + i * 60, 60, output, ANOMALY_OUTPUT_DIM)) return false;
        for (unsigned j = 0; j < ANOMALY_OUTPUT_DIM; ++j) {
            const int delta = output[j] - anomaly_smoke_output[i * ANOMALY_OUTPUT_DIM + j];
            max_error = std::max(max_error, std::abs(delta));
        }
    }

    for (unsigned i = 0; i < 100; ++i) {
        if (aq_model_invoke(anomaly_smoke_input, 60, output, ANOMALY_OUTPUT_DIM)) return false;
    }
    static int64_t times[1000];
    for (unsigned i = 0; i < 1000; ++i) {
        const int64_t began = esp_timer_get_time();
        if (aq_model_invoke(anomaly_smoke_input, 60, output, ANOMALY_OUTPUT_DIM)) return false;
        times[i] = esp_timer_get_time() - began;
        if ((i + 1) % 100 == 0) vTaskDelay(1);
    }
    std::sort(times, times + 1000);
    ESP_LOGI(TAG, "BENCH model=anomaly bytes=%u load_us=%" PRId64
             " n=1000 p50_us=%" PRId64 " p95_us=%" PRId64 " p99_us=%" PRId64
             " arena_used=%u arena_cap=%u internal_free_before=%u internal_free_after=%u"
             " internal_min_free=%u psram_free=%u smoke_max_lsb=%d smoke_pass=%d",
             (unsigned)anomaly_model_len, load_us, times[499], times[949], times[989],
             (unsigned)aq_model_arena_used(), (unsigned)aq_model_arena_capacity(), (unsigned)before,
             (unsigned)heap_caps_get_free_size(MALLOC_CAP_INTERNAL),
             (unsigned)heap_caps_get_minimum_free_size(MALLOC_CAP_INTERNAL),
             (unsigned)heap_caps_get_free_size(MALLOC_CAP_SPIRAM), max_error, max_error <= 2);
    return max_error <= 2;
}

static void check_independent_alert()
{
    aq_alert_state_t policy{};
    const aq_alert_config_t config = {{75, 150, 1500, 35, 2}, 5, 10, 100, 1, .5, 3, 120000, 180000};
    const aq_alert_sample_t sample = {{10, 12, 20, 1800, 38, 50}, false, true, 5000};
    const aq_alert_ai_t failed = {true, false, false, 0, 5000};
    aq_alert_result_t alert{};
    const int status = aq_alert_step(&policy, &config, &sample, &failed, &alert);
    ESP_LOGI(TAG, "POLICY_FIXTURE err=%d threshold_bits=%u faults=%u safety=%d ai_degraded=%d",
             status, (unsigned)alert.threshold_bits, (unsigned)alert.sensor_fault_bits,
             alert.safety_alert, alert.ai_degraded);
}

extern "C" void app_main()
{
    ESP_LOGI(TAG, "DALTON replay, one Autoencoder inference every 5 s after initialization");
    check_independent_alert();
    if (!benchmark_autoencoder()) return;

    const aq_autoencoder_t model = {anomaly_model, anomaly_model_len};
    float features[60], baseline;
    if (!aq_features_ae(golden_raw_ring, features)) return;
    const int status = aq_ai_score_features(&model, features, &baseline);
    if (status) return;
    ESP_LOGI(TAG, "PIPELINE_REPLAY err=0 score=%.7f thr=%.7f source=DALTON",
             (double)baseline, (double)AQ_ANOMALY_THRESHOLD);

    static aq_fast_ai_t detector;
    if (!aq_fast_ai_seed(&detector, golden_raw_ring)) return;
    float sample[AQ_FAST_CHANNELS];
    std::memcpy(sample, golden_raw_ring[AQ_FAST_HISTORY - 1], sizeof(sample));
    TickType_t wake = xTaskGetTickCount();
    // Repeat the last recorded minute, then inject a labelled dust rise.
    for (uint64_t slot = 1; slot <= 60; ++slot) {
        vTaskDelayUntil(&wake, pdMS_TO_TICKS(AQ_AI_CADENCE_MS));
        if (slot == 13) {
            sample[0] += 180.0f;
            sample[1] += 280.0f;
            sample[2] += 320.0f;
        }
        const bool minute = slot % AQ_FAST_SAMPLES == 0;
        const aq_fast_input_t in = {slot, sample, minute ? sample : nullptr,
                                    true, minute, AQ_ANOMALY_THRESHOLD};
        aq_fast_result_t result{};
        const int64_t before = esp_timer_get_time();
        if (!aq_fast_ai_step(&detector, &in, aq_ai_score_features, &model, &result)) continue;
        const int64_t duration = esp_timer_get_time() - before;
        ESP_LOGI(TAG, "[ai] t=%" PRIu64 " err=%.7f thr=%.7f state=%s dt_us=%" PRId64
                 " scored=%d confirm_event=%d source=%s",
                 slot * AQ_AI_CADENCE_MS, (double)result.error, (double)result.threshold,
                 aq_fast_state_name(result.state), duration, result.scored, result.new_confirmation,
                 slot >= 13 ? "DALTON_PM25_SIM" : "DALTON");
    }
}
