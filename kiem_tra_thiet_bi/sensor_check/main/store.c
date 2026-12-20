#include "store.h"

#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/time.h>
#include <time.h>

#include "ai/aq_ae.h"
#include "ai/aq_features.h"
#include "ai/aq_forecast.h"

#ifdef STORE_HOST
#include <pthread.h>
static pthread_mutex_t s_mu = PTHREAD_MUTEX_INITIALIZER;
#define LOCK() pthread_mutex_lock(&s_mu)
#define UNLOCK() pthread_mutex_unlock(&s_mu)
double store_host_up;
static void *big_alloc(size_t n, bool *big)
{
    *big = true;
    return calloc(1, n);
}
static double up_now(void)
{
    return store_host_up;
}
#else
#include "esp_heap_caps.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
static SemaphoreHandle_t s_mu;
#define LOCK() xSemaphoreTake(s_mu, portMAX_DELAY)
#define UNLOCK() xSemaphoreGive(s_mu)
static void *big_alloc(size_t n, bool *big)
{
    void *p = heap_caps_calloc(1, n, MALLOC_CAP_SPIRAM);
    *big = p != NULL;
    return p;
}
static double up_now(void)
{
    return (double)esp_timer_get_time() / 1e6;
}
#endif

#define WARMUP_S 60.0f
#define MIN_SAMPLES 8
#define DEBOUNCE_MIN 3
#define DAY_MIN 1440
#define WEEK_MIN (7 * 1440)
#define EPOCH_OK 1704067200.0

static const char *const METRICS[6] = { "pm1", "pm25", "pm10", "co2", "temp", "rh" };

typedef struct {
    int32_t u;
    float v[6];
} rec_t;

typedef struct {
    int32_t u;
    float f[4];
} fc_t;

typedef struct {
    int32_t u;
    float ratio;
    int32_t an;
} ai_t;

typedef struct {
    uint8_t *buf;
    int esz;
    int cap;
    int head;
    int n;
} ring_t;

static ring_t s_hist;
static ring_t s_fch;
static ring_t s_aih;

static store_sample_t s_last;
static bool s_have_last;
static float s_mark_up = -1.0f;

static int s_bucket_min = -1;
static int s_pm_n;
static int s_sc_n;
static int s_sh_n;
static double s_sum[10];

static float s_run[AQF_RING][6];
static int s_run_n;
static int32_t s_run_u;

static rec_t s_minute;
static bool s_have_minute;
static fc_t s_fc;
static bool s_have_fc;
static int s_hot;
static float s_score;
static ai_t s_ai;
static bool s_have_ai;

static void ring_init(ring_t *r, int esz, int cap_big, int cap_small)
{
    bool big = false;
    r->esz = esz;
    r->buf = big_alloc((size_t)esz * (size_t)cap_big, &big);
    r->cap = cap_big;
    if (!big) {
        r->buf = calloc((size_t)cap_small, (size_t)esz);
        r->cap = cap_small;
    }
    r->head = 0;
    r->n = 0;
}

static void ring_push(ring_t *r, const void *e)
{
    if (r->buf == NULL) {
        return;
    }
    memcpy(r->buf + (size_t)r->head * (size_t)r->esz, e, (size_t)r->esz);
    r->head = (r->head + 1) % r->cap;
    if (r->n < r->cap) {
        r->n++;
    }
}

static const void *ring_at(const ring_t *r, int i)
{
    int idx = (r->head - r->n + i + r->cap) % r->cap;
    return r->buf + (size_t)idx * (size_t)r->esz;
}

static float r2(double v)
{
    return (float)(round(v * 100.0) / 100.0);
}

#ifdef STORE_HOST
double store_host_base;
double store_epoch_now(void)
{
    return store_host_up + store_host_base;
}
#else
double store_epoch_now(void)
{
    struct timeval tv;
    gettimeofday(&tv, NULL);
    return (double)tv.tv_sec + (double)tv.tv_usec / 1e6;
}
#endif

bool store_time_ok(void)
{
    return store_epoch_now() > EPOCH_OK;
}

void store_set_time(double epoch)
{
    struct timeval tv = { .tv_sec = (time_t)epoch, .tv_usec = 0 };
    settimeofday(&tv, NULL);
}

static double epoch_of(double up)
{
    return up + (store_epoch_now() - up_now());
}

void store_init(void)
{
#ifndef STORE_HOST
    s_mu = xSemaphoreCreateMutex();
#endif
    ring_init(&s_hist, (int)sizeof(rec_t), WEEK_MIN, DAY_MIN);
    ring_init(&s_fch, (int)sizeof(fc_t), WEEK_MIN, DAY_MIN);
    ring_init(&s_aih, (int)sizeof(ai_t), WEEK_MIN, DAY_MIN);
}

static void reset_run(void)
{
    s_run_n = 0;
    s_hot = 0;
}

static void run_models(int32_t u)
{
    float out[4];
    float x[60];
    if (store_time_ok()) {
        time_t t = (time_t)epoch_of((double)u);
        struct tm lt;
        localtime_r(&t, &lt);
        if (aq_forecast_predict((const float(*)[6])s_run, lt.tm_hour, lt.tm_min, (lt.tm_wday + 6) % 7, out)) {
            s_fc.u = u;
            for (int i = 0; i < 4; i++) {
                s_fc.f[i] = r2(out[i]);
            }
            s_have_fc = true;
            ring_push(&s_fch, &s_fc);
        }
    }
    if (aq_features_ae((const float(*)[6])s_run, x)) {
        s_score = aq_ae_score(x);
        s_hot = s_score > aq_ae_threshold() ? s_hot + 1 : 0;
        s_ai.u = u;
        s_ai.ratio = r2((double)s_score / (double)aq_ae_threshold());
        s_ai.an = s_hot >= DEBOUNCE_MIN;
        s_have_ai = true;
        ring_push(&s_aih, &s_ai);
    }
}

static void close_minute(void)
{
    rec_t rec;
    int32_t u = (int32_t)s_bucket_min * 60;
    bool ok = s_pm_n >= MIN_SAMPLES && s_sc_n >= MIN_SAMPLES;
    if (ok) {
        rec.u = u;
        rec.v[0] = r2(s_sum[0] / s_pm_n);
        rec.v[1] = r2(s_sum[1] / s_pm_n);
        rec.v[2] = r2(s_sum[2] / s_pm_n);
        rec.v[3] = r2(s_sum[3] / s_sc_n);
        if (s_sh_n >= MIN_SAMPLES) {
            rec.v[4] = r2(s_sum[6] / s_sh_n);
            rec.v[5] = r2(s_sum[7] / s_sh_n);
        } else {
            rec.v[4] = r2(s_sum[4] / s_sc_n);
            rec.v[5] = r2(s_sum[5] / s_sc_n);
        }
    }
    s_pm_n = 0;
    s_sc_n = 0;
    s_sh_n = 0;
    memset(s_sum, 0, sizeof s_sum);
    if (!ok) {
        reset_run();
        return;
    }
    if (s_run_n > 0 && rec.u - s_run_u != 60) {
        reset_run();
    }
    if (s_run_n == AQF_RING) {
        memmove(s_run[0], s_run[1], sizeof(float) * 6 * (AQF_RING - 1));
        s_run_n--;
    }
    memcpy(s_run[s_run_n], rec.v, sizeof rec.v);
    s_run_n++;
    s_run_u = rec.u;
    ring_push(&s_hist, &rec);
    s_minute = rec;
    s_have_minute = true;
    if (s_run_n == AQF_RING) {
        run_models(rec.u);
    }
}

void store_sample(const store_sample_t *s)
{
    LOCK();
    s_last = *s;
    s_have_last = true;
    int m = (int)floorf(s->up / 60.0f);
    if (s_bucket_min >= 0 && m != s_bucket_min) {
        close_minute();
    }
    s_bucket_min = m;
    if (s->up >= WARMUP_S) {
        if (s->pms_ok && !isnan(s->pm25)) {
            s_pm_n++;
            s_sum[0] += s->pm1;
            s_sum[1] += s->pm25;
            s_sum[2] += s->pm10;
        }
        if (s->scd_ok && !isnan(s->co2)) {
            s_sc_n++;
            s_sum[3] += s->co2;
            s_sum[4] += s->temp_scd;
            s_sum[5] += s->rh_scd;
        }
        if (s->sht_ok && !isnan(s->temp_sht)) {
            s_sh_n++;
            s_sum[6] += s->temp_sht;
            s_sum[7] += s->rh_sht;
        }
    }
    UNLOCK();
}

void store_mark(float up)
{
    LOCK();
    s_mark_up = up;
    UNLOCK();
}

int store_run_min(void)
{
    return s_run_n;
}

typedef struct {
    store_emit_fn emit;
    void *ctx;
    char buf[512];
    int n;
} out_t;

static void out_flush(out_t *o)
{
    if (o->n > 0) {
        o->emit(o->ctx, o->buf, (size_t)o->n);
        o->n = 0;
    }
}

static void outf(out_t *o, const char *fmt, ...)
{
    char tmp[256];
    va_list ap;
    va_start(ap, fmt);
    int k = vsnprintf(tmp, sizeof tmp, fmt, ap);
    va_end(ap);
    if (k < 0) {
        return;
    }
    if (k >= (int)sizeof tmp) {
        k = (int)sizeof tmp - 1;
    }
    if (o->n + k > (int)sizeof o->buf) {
        out_flush(o);
    }
    memcpy(o->buf + o->n, tmp, (size_t)k);
    o->n += k;
}

static void out_num(out_t *o, float v, int dp)
{
    if (isnan(v) || isinf(v)) {
        outf(o, "null");
    } else {
        outf(o, "%.*f", dp, (double)v);
    }
}

static void out_iso(out_t *o, double epoch)
{
    char b[40];
    time_t t = (time_t)epoch;
    struct tm lt;
    localtime_r(&t, &lt);
    strftime(b, sizeof b, "%Y-%m-%dT%H:%M:%S+07:00", &lt);
    outf(o, "\"%s\"", b);
}

static const char *jb(bool b)
{
    return b ? "true" : "false";
}

void store_json_latest(store_emit_fn emit, void *ctx, const char *net_json)
{
    out_t o = { .emit = emit, .ctx = ctx, .n = 0 };
    LOCK();
    outf(&o, "{\"device\":true,\"now\":%.3f,\"time_ok\":%s,\"broker\":false,\"events\":[],\"forecast_on\":true,\"edge_on\":true,\"run_min\":%d,\"mark_ts\":",
         store_epoch_now(), jb(store_time_ok()), s_run_n);
    if (s_mark_up >= 0.0f) {
        outf(&o, "%.0f", epoch_of(s_mark_up));
    } else {
        outf(&o, "null");
    }
    outf(&o, ",\"net\":%s,\"topics\":{\"aq/sys/airguard-e9\":{\"status\":\"online\"}", net_json ? net_json : "null");
    if (s_have_last) {
        const store_sample_t *s = &s_last;
        outf(&o, ",\"aq/sensor/raw\":{\"ts\":");
        out_iso(&o, epoch_of(s->up));
        outf(&o, ",\"flags\":{\"pms_ok\":%s,\"scd_ok\":%s,\"sht_ok\":%s},\"pm1\":", jb(s->pms_ok), jb(s->scd_ok), jb(s->sht_ok));
        out_num(&o, s->pms_ok ? s->pm1 : NAN, 0);
        outf(&o, ",\"pm25\":");
        out_num(&o, s->pms_ok ? s->pm25 : NAN, 0);
        outf(&o, ",\"pm10\":");
        out_num(&o, s->pms_ok ? s->pm10 : NAN, 0);
        outf(&o, ",\"co2\":");
        out_num(&o, s->scd_ok ? s->co2 : NAN, 0);
        outf(&o, ",\"temp\":");
        out_num(&o, s->sht_ok ? s->temp_sht : (s->scd_ok ? s->temp_scd : NAN), 2);
        outf(&o, ",\"rh\":");
        out_num(&o, s->sht_ok ? s->rh_sht : (s->scd_ok ? s->rh_scd : NAN), 2);
        outf(&o, "}");
    }
    if (s_have_minute) {
        outf(&o, ",\"aq/sensor/minute\":{\"ts\":");
        out_iso(&o, epoch_of(s_minute.u));
        for (int i = 0; i < 6; i++) {
            outf(&o, ",\"%s\":", METRICS[i]);
            out_num(&o, s_minute.v[i], 2);
        }
        outf(&o, ",\"flags\":{\"pms_ok\":true,\"scd_ok\":true}}");
    }
    if (s_have_fc) {
        outf(&o, ",\"aq/forecast\":{\"ts\":");
        out_iso(&o, epoch_of(s_fc.u));
        outf(&o, ",\"horizon_min\":[30,60],\"pm25\":[%.2f,%.2f],\"co2\":[%.2f,%.2f],\"model\":\"LightGBM trên ESP32-S3\"}",
             (double)s_fc.f[0], (double)s_fc.f[1], (double)s_fc.f[2], (double)s_fc.f[3]);
    }
    if (s_have_ai) {
        outf(&o, ",\"aq/ai\":{\"ts\":");
        out_iso(&o, epoch_of(s_ai.u));
        outf(&o, ",\"score\":%.4f,\"threshold\":%.4f,\"ratio\":%.2f,\"hot_min\":%d,\"debounce_min\":%d,\"is_anomaly\":%s,\"model\":\"Autoencoder INT8 trên ESP32-S3\"}",
             (double)s_score, (double)aq_ae_threshold(), (double)s_ai.ratio, s_hot, DEBOUNCE_MIN, jb(s_ai.an != 0));
    }
    outf(&o, "}}");
    UNLOCK();
    out_flush(&o);
}

static int clamp_hours(int h)
{
    return h < 1 ? 1 : (h > 168 ? 168 : h);
}

bool store_json_history(store_emit_fn emit, void *ctx, const char *metric, int hours)
{
    int k = -1;
    for (int i = 0; i < 6; i++) {
        if (strcmp(metric, METRICS[i]) == 0) {
            k = i;
        }
    }
    if (k < 0) {
        return false;
    }
    out_t o = { .emit = emit, .ctx = ctx, .n = 0 };
    hours = clamp_hours(hours);
    LOCK();
    double off = store_epoch_now() - up_now();
    double cut = up_now() - (double)hours * 3600.0;
    bool first = true;
    double acc = 0.0;
    int cnt = 0;
    long bucket = -1;
    outf(&o, "{\"metric\":\"%s\",\"points\":[", metric);
    for (int i = 0; i < s_hist.n; i++) {
        const rec_t *r = ring_at(&s_hist, i);
        if ((double)r->u <= cut || isnan(r->v[k])) {
            continue;
        }
        long t = (long)((double)r->u + off);
        if (hours <= 24) {
            outf(&o, "%s[%ld,", first ? "" : ",", t);
            out_num(&o, r->v[k], 2);
            outf(&o, "]");
            first = false;
            continue;
        }
        long b = t - t % 600;
        if (bucket >= 0 && b != bucket) {
            outf(&o, "%s[%ld,%.2f]", first ? "" : ",", bucket, acc / cnt);
            first = false;
            acc = 0.0;
            cnt = 0;
        }
        bucket = b;
        acc += r->v[k];
        cnt++;
    }
    if (cnt > 0) {
        outf(&o, "%s[%ld,%.2f]", first ? "" : ",", bucket, acc / cnt);
    }
    outf(&o, "]}");
    UNLOCK();
    out_flush(&o);
    return true;
}

void store_json_forecast_history(store_emit_fn emit, void *ctx, int hours)
{
    out_t o = { .emit = emit, .ctx = ctx, .n = 0 };
    hours = clamp_hours(hours);
    LOCK();
    double off = store_epoch_now() - up_now();
    double cut = up_now() - (double)hours * 3600.0;
    bool first = true;
    outf(&o, "{\"points\":[");
    for (int i = 0; i < s_fch.n; i++) {
        const fc_t *r = ring_at(&s_fch, i);
        if ((double)r->u <= cut) {
            continue;
        }
        outf(&o, "%s[%ld,%.2f,%.2f,%.2f,%.2f]", first ? "" : ",", (long)((double)r->u + off),
             (double)r->f[0], (double)r->f[1], (double)r->f[2], (double)r->f[3]);
        first = false;
    }
    outf(&o, "]}");
    UNLOCK();
    out_flush(&o);
}

void store_json_ai_history(store_emit_fn emit, void *ctx, int hours)
{
    out_t o = { .emit = emit, .ctx = ctx, .n = 0 };
    hours = clamp_hours(hours);
    LOCK();
    double off = store_epoch_now() - up_now();
    double cut = up_now() - (double)hours * 3600.0;
    bool first = true;
    outf(&o, "{\"threshold\":%.6f,\"points\":[", (double)aq_ae_threshold());
    for (int i = 0; i < s_aih.n; i++) {
        const ai_t *r = ring_at(&s_aih, i);
        if ((double)r->u <= cut) {
            continue;
        }
        outf(&o, "%s[%ld,%.2f,%d]", first ? "" : ",", (long)((double)r->u + off), (double)r->ratio, (int)r->an);
        first = false;
    }
    outf(&o, "]}");
    UNLOCK();
    out_flush(&o);
}
