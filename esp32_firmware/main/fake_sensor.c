/*
 * fake_sensor.c - Du lieu gia lap cho demo (KHONG phai so do that).
 * Chuyen tu aq_monitor/tools/fake_publisher.c (ban Pi) sang ham dung chung.
 * Ngoai pham vi MISRA (cong cu demo, dung snprintf/double) - ghi trong docs.
 */
#include "fake_sensor.h"
#include <stdio.h>
#include <string.h>
#include "aq_topics.h"

static const double PM_BOUNDS[5]  = { 9.0, 35.4, 55.4, 125.4, 225.4 };
static const double CO2_BOUNDS[5] = { 799, 1000, 1500, 2000, 5000 };
static const char  *LEVEL_VI[6]   = { "Tốt", "Trung bình", "Kém (nhóm nhạy cảm)", "Xấu", "Rất xấu", "Nguy hại" };

static int level_of(const double *b, double v)
{
    int i = 0;
    while ((i < 5) && (v > b[i])) {
        i++;
    }
    return i + 1;
}

void fake_iso(time_t t, char *out, size_t cap)
{
    struct tm tm;
    localtime_r(&t, &tm);
    size_t n = strftime(out, cap, "%Y-%m-%dT%H:%M:%S+07:00", &tm);
    if (n == 0U) {
        out[0] = '\0';
    }
}

void fake_init(fake_state_t *s, const char *scen)
{
    memset(s, 0, sizeof(*s));
    s->scen = scen;
    s->pm25 = 8.0;
    s->co2 = 620.0;
    s->temp = 27.0;
    s->rh = 58.0;
}

void fake_step(fake_state_t *s, time_t now, uint32_t per_minute, fake_pub_fn pub)
{
    char ts[32];
    char js[480];
    double wob = (double)((s->k * 7U) % 5U) * 0.3;   /* dao dong nho, tat dinh */
    fake_iso(now, ts, sizeof ts);

    if ((strcmp(s->scen, "nau_an") == 0) && (s->k >= 3U)) {
        s->pm25 = (s->pm25 < 150.0) ? s->pm25 * 1.35 : 150.0;
        s->temp += 0.05;
        s->rh += 0.2;
    } else if ((strcmp(s->scen, "dong_nguoi") == 0) && (s->k >= 3U)) {
        s->co2 += 40.0;
    } else {
        s->pm25 = 8.0 + wob;
    }
    (void)snprintf(js, sizeof js,
                   "{\"ts\":\"%s\",\"pm1\":%.1f,\"pm25\":%.1f,\"pm10\":%.1f,\"co2\":%.0f,"
                   "\"temp\":%.1f,\"rh\":%.1f,\"flags\":{\"pms_ok\":true,\"scd_ok\":true}}",
                   ts, s->pm25 * 0.7, s->pm25, s->pm25 * 1.4 + wob, s->co2 + wob, s->temp, s->rh);
    pub(AQ_TOPIC_SENSOR_RAW, js, AQ_QOS_SENSOR_RAW, false);

    if ((per_minute > 0U) && ((s->k % per_minute) == 0U)) {
        pub(AQ_TOPIC_SENSOR_MINUTE, js, AQ_QOS_SENSOR_MINUTE, false);
        int lp = level_of(PM_BOUNDS, s->pm25);
        int lc = level_of(CO2_BOUNDS, s->co2);
        int L = (lp > lc) ? lp : lc;
        (void)snprintf(js, sizeof js,
                       "{\"ts\":\"%s\",\"level\":%d,\"level_name\":\"%s\",\"worst\":\"%s\",\"alert\":\"%s\"}",
                       ts, L, LEVEL_VI[L - 1], (lp >= lc) ? "pm25" : "co2", (L >= 3) ? "ALERT" : "NORMAL");
        pub(AQ_TOPIC_STATE, js, AQ_QOS_STATE, true);
        (void)snprintf(js, sizeof js,
                       "{\"ts\":\"%s\",\"model\":\"forecast-demo\",\"horizon_min\":[30,60],"
                       "\"pm25\":[%.1f,%.1f],\"co2\":[%.0f,%.0f],\"p_exceed\":{\"pm25\":%.2f,\"co2\":%.2f}}",
                       ts, s->pm25 * 1.1, s->pm25 * 1.15, s->co2 + 30.0, s->co2 + 55.0,
                       (s->pm25 > 30.0) ? 0.8 : 0.1, (s->co2 > 900.0) ? 0.7 : 0.05);
        pub(AQ_TOPIC_FORECAST, js, AQ_QOS_FORECAST, false);
    }
    if (!s->alerted && (strcmp(s->scen, "nau_an") == 0) && (s->pm25 > 40.0)) {
        (void)snprintf(js, sizeof js,
                       "{\"ts\":\"%s\",\"model\":\"anomaly-demo\",\"score\":0.87,\"is_anomaly\":true,"
                       "\"cause\":\"nau_an\",\"cause_vi\":\"Nấu ăn / chiên rán\",\"confidence\":0.74,"
                       "\"evidence\":[\"pm25 tăng nhanh\",\"temp tăng\",\"rh tăng\"]}", ts);
        pub(AQ_TOPIC_ANOMALY, js, AQ_QOS_ANOMALY, false);
        s->alerted = true;
    }
    if (!s->alerted && (strcmp(s->scen, "dong_nguoi") == 0) && (s->co2 > 1100.0)) {
        (void)snprintf(js, sizeof js,
                       "{\"ts\":\"%s\",\"model\":\"anomaly-demo\",\"score\":0.71,\"is_anomaly\":true,"
                       "\"cause\":\"dong_nguoi\",\"cause_vi\":\"Đông người / thiếu thông gió\",\"confidence\":0.66,"
                       "\"evidence\":[\"co2 +40 ppm/chu kỳ\",\"pm25 ổn định\"]}", ts);
        pub(AQ_TOPIC_ANOMALY, js, AQ_QOS_ANOMALY, false);
        s->alerted = true;
    }
    s->k++;
}

#ifdef ESP_PLATFORM
#include "aq_bus.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

static void to_bus(const char *topic, const char *json, uint8_t qos, bool retain)
{
    (void)aq_bus_publish_str(AQBUS_SRC_LOCAL, topic, json, qos, retain);
}

static void fake_task(void *arg)
{
    fake_state_t s;
    (void)arg;
    fake_init(&s, "nau_an");
    for (;;) {
        fake_step(&s, time(NULL), 12U, to_bus);   /* 12 x 5 s = 1 phut */
        vTaskDelay(pdMS_TO_TICKS(5000));
    }
}

void fake_sensor_start(void)
{
    (void)xTaskCreate(fake_task, "fake_sensor", 4096, NULL, 4, NULL);
}
#endif
