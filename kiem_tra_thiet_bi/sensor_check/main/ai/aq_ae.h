#pragma once
#include <stdint.h>

void aq_ae_invoke_q(const int8_t in[60], int8_t out[60]);
float aq_ae_score(const float x[60]);
float aq_ae_threshold(void);
