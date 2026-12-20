#include "aq_forecast.h"

#include <math.h>

#include "aq_forecast_model.h"

#define V_PM1 0
#define V_PM25 1
#define V_PM10 2
#define V_CO2 3
#define V_TEMP 4
#define V_RH 5

static double col(const float ring[AQF_RING][6], int v, int lag)
{
    return (double)ring[AQF_RING - 1 - lag][v];
}

static void mean_std(const float ring[AQF_RING][6], int v, int w, double *m, double *s)
{
    double sum = 0.0;
    double sq = 0.0;
    for (int i = 0; i < w; i++) {
        sum += col(ring, v, i);
    }
    *m = sum / w;
    for (int i = 0; i < w; i++) {
        double d = col(ring, v, i) - *m;
        sq += d * d;
    }
    *s = sqrt(sq / (w - 1));
}

bool aq_forecast_features(const float ring[AQF_RING][6], int hour, int minute, int dow, float feat[45])
{
    static const int LAGS[9] = { 0, 1, 2, 5, 10, 15, 30, 45, 60 };
    static const int WIN[3] = { 10, 30, 60 };
    static const int DIF[3] = { 5, 15, 30 };
    static const int VARS[2] = { V_PM25, V_CO2 };
    int k = 0;
    for (int i = 0; i < AQF_RING; i++) {
        for (int v = 0; v < 6; v++) {
            if (!isfinite(ring[i][v])) {
                return false;
            }
        }
    }
    for (int a = 0; a < 2; a++) {
        int v = VARS[a];
        for (int i = 0; i < 9; i++) {
            feat[k++] = (float)col(ring, v, LAGS[i]);
        }
        for (int i = 0; i < 3; i++) {
            double m;
            double s;
            mean_std(ring, v, WIN[i], &m, &s);
            feat[k++] = (float)m;
            feat[k++] = (float)s;
        }
        for (int i = 0; i < 3; i++) {
            feat[k++] = (float)(col(ring, v, 0) - col(ring, v, DIF[i]));
        }
    }
    feat[k++] = (float)col(ring, V_PM10, 0);
    feat[k++] = (float)(col(ring, V_PM25, 0) / (col(ring, V_PM10, 0) + 1.0));
    feat[k++] = (float)col(ring, V_TEMP, 0);
    feat[k++] = (float)col(ring, V_RH, 0);
    feat[k++] = (float)(col(ring, V_TEMP, 0) - col(ring, V_TEMP, 15));
    feat[k++] = (float)(col(ring, V_RH, 0) - col(ring, V_RH, 15));
    double h = hour + minute / 60.0;
    feat[k++] = (float)sin(2.0 * M_PI * h / 24.0);
    feat[k++] = (float)cos(2.0 * M_PI * h / 24.0);
    feat[k++] = (float)dow;
    return k == AQF_N_FEAT;
}

static float run_model(const aqf_node_t *nodes, const float *leaves, const uint16_t *toff, const uint16_t *loff, int ntree, const float *x)
{
    float sum = 0.0f;
    for (int t = 0; t < ntree; t++) {
        const aqf_node_t *n = nodes + toff[t];
        int i = 0;
        bool single = (t + 1 < ntree ? toff[t + 1] : 0xFFFF) == toff[t];
        if (single) {
            sum += leaves[loff[t]];
            continue;
        }
        while (i >= 0) {
            i = x[n[i].f] <= n[i].t ? n[i].l : n[i].r;
        }
        sum += leaves[loff[t] + (~i)];
    }
    return sum;
}

bool aq_forecast_predict(const float ring[AQF_RING][6], int hour, int minute, int dow, float out[4])
{
    float f[45];
    float x[AQF_N_USE];
    float d[4];
    if (!aq_forecast_features(ring, hour, minute, dow, f)) {
        return false;
    }
    for (int i = 0; i < AQF_N_USE; i++) {
        x[i] = f[AQF_USE[i]];
    }
    d[0] = run_model(AQF_NODES_0, AQF_LEAVES_0, AQF_TOFF_0, AQF_LOFF_0, AQF_NTREE_0, x);
    d[1] = run_model(AQF_NODES_1, AQF_LEAVES_1, AQF_TOFF_1, AQF_LOFF_1, AQF_NTREE_1, x);
    d[2] = run_model(AQF_NODES_2, AQF_LEAVES_2, AQF_TOFF_2, AQF_LOFF_2, AQF_NTREE_2, x);
    d[3] = run_model(AQF_NODES_3, AQF_LEAVES_3, AQF_TOFF_3, AQF_LOFF_3, AQF_NTREE_3, x);
    float now[4] = { ring[AQF_RING - 1][V_PM25], ring[AQF_RING - 1][V_PM25], ring[AQF_RING - 1][V_CO2], ring[AQF_RING - 1][V_CO2] };
    for (int i = 0; i < 4; i++) {
        float v = now[i] + (AQF_ENABLED[i] ? d[i] : 0.0f);
        out[i] = v > 0.0f ? v : 0.0f;
    }
    return true;
}
