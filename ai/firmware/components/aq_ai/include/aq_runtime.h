#pragma once

#include "aq_fast_ai.h"
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    const uint8_t *model;
    size_t bytes;
} aq_autoencoder_t;

/* Run in the AI task. Serialize access to the interpreter during model updates. */
int aq_ai_score_features(const void *context, const float features[60], float *error);

#ifdef __cplusplus
}
#endif
