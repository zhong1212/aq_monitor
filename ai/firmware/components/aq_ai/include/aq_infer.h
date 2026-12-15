#pragma once
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
/* Single AI task owns this engine. File/model bytes must remain valid until
   another model is loaded. Both OTA slot switch and inference need the same lock. */
int aq_model_load(const uint8_t *data,size_t size);
int aq_model_invoke(const int8_t *input,size_t input_count,int8_t *output,size_t output_count);
int aq_model_quantize_input(const float *input,size_t count,int8_t *output);
float aq_model_output_scale(void);
int aq_model_output_zero(void);
size_t aq_model_arena_used(void);
size_t aq_model_arena_capacity(void);
#ifdef __cplusplus
}
#endif
