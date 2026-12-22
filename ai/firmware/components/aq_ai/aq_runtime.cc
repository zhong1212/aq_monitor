#include "aq_runtime.h"
#include "aq_infer.h"

#include <cmath>

extern "C" int aq_ai_score_features(const void *context, const float features[60], float *error)
{
    if (!context || !features || !error) return -1;

    const auto *model = static_cast<const aq_autoencoder_t *>(context);
    int8_t encoded[60], reconstructed[60];
    int status = aq_model_load(model->model, model->bytes);
    if (!status) status = aq_model_quantize_input(features, 60, encoded);
    if (!status) status = aq_model_invoke(encoded, 60, reconstructed, 60);
    if (status) return status;

    const float scale = aq_model_output_scale();
    const int zero = aq_model_output_zero();
    double squared_error = 0.0;
    for (unsigned i = 0; i < 60; ++i) {
        const double residual = (reconstructed[i] - zero) * scale - features[i];
        squared_error += residual * residual;
    }
    *error = static_cast<float>(squared_error / 60.0);
    return std::isfinite(*error) ? 0 : -2;
}
