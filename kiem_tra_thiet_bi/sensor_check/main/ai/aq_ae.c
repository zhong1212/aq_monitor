#include "aq_ae.h"

#include <math.h>

#include "aq_ae_model.h"

static void dense(const int8_t *x, int nin, int xz, const int8_t *w, const int32_t *b, const double *m, int nout, int yz, int relu, int8_t *y)
{
    for (int o = 0; o < nout; o++) {
        int32_t acc = b[o];
        const int8_t *row = w + o * nin;
        for (int i = 0; i < nin; i++) {
            acc += ((int32_t)x[i] - xz) * (int32_t)row[i];
        }
        int32_t v = (int32_t)lround((double)acc * m[o]) + yz;
        int32_t lo = relu ? yz : -128;
        if (lo < -128) {
            lo = -128;
        }
        if (v < lo) {
            v = lo;
        }
        if (v > 127) {
            v = 127;
        }
        y[o] = (int8_t)v;
    }
}

void aq_ae_invoke_q(const int8_t in[60], int8_t out[60])
{
    int8_t h0[AE0_OUT];
    int8_t h1[AE1_OUT];
    int8_t h2[AE2_OUT];
    dense(in, AE0_IN, AE0_XZ, AE0_W, AE0_B, AE0_M, AE0_OUT, AE0_YZ, AE0_RELU, h0);
    dense(h0, AE1_IN, AE1_XZ, AE1_W, AE1_B, AE1_M, AE1_OUT, AE1_YZ, AE1_RELU, h1);
    dense(h1, AE2_IN, AE2_XZ, AE2_W, AE2_B, AE2_M, AE2_OUT, AE2_YZ, AE2_RELU, h2);
    dense(h2, AE3_IN, AE3_XZ, AE3_W, AE3_B, AE3_M, AE3_OUT, AE3_YZ, AE3_RELU, out);
}

float aq_ae_score(const float x[60])
{
    int8_t q[60];
    int8_t y[60];
    double sum = 0.0;
    for (int i = 0; i < 60; i++) {
        long v = lroundf(x[i] / AE_IN_SCALE) + AE_IN_ZP;
        q[i] = (int8_t)(v < -128 ? -128 : (v > 127 ? 127 : v));
    }
    aq_ae_invoke_q(q, y);
    for (int i = 0; i < 60; i++) {
        double d = ((double)y[i] - AE_OUT_ZP) * AE_OUT_SCALE - x[i];
        sum += d * d;
    }
    return (float)(sum / 60.0);
}

float aq_ae_threshold(void)
{
    return AE_THRESHOLD;
}
