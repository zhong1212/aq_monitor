/*
 * fake_sensor.c - Du lieu gia lap cho demo (KHONG phai so do that). MISRA C:2012.
 * Moi dai luong luu dang so nguyen x100; JSON dung aq_buf (khong snprintf/double).
 */
#include "fake_sensor.h"
#include "aq_buf.h"
#include "aq_topics.h"
#ifdef ESP_PLATFORM
#include "aq_bus.h"
#include "aq_clock.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#endif

#define JSON_MAX 480U
#define TS_MAX   32U

/* Muc 1..6 theo nguong (gia tri x100). */
static int32_t level_of(const int32_t *bounds, int32_t v)
{
    int32_t  lv = 1;
    uint32_t i = 0U;
    while ((i < 5U) && (v > bounds[i])) {
        lv++;
        i++;
    }
    return lv;
}

/* Gia tri x100 -> chuoi 1 hoac 0 chu so thap phan (lam tron, gia tri >= 0). */
static void put_1dp(aq_buf_t *b, int32_t v_c)
{
    aq_buf_fixed(b, (v_c + 5) / 10, 1U);
}

static void put_0dp(aq_buf_t *b, int32_t v_c)
{
    aq_buf_i32(b, (v_c + 50) / 100);
}

static void put_ts(aq_buf_t *b, const char *ts)
{
    aq_buf_str(b, "{\"ts\":\"");
    aq_buf_str(b, ts);
    aq_buf_char(b, '"');
}

void fake_init(fake_state_t *s, const char *scen)
{
    s->scen = FAKE_SCEN_NORMAL;
    if (aq_streq(scen, "nau_an")) {
        s->scen = FAKE_SCEN_COOKING;
    } else if (aq_streq(scen, "dong_nguoi")) {
        s->scen = FAKE_SCEN_CROWD;
    } else {
        /* binh_thuong */
    }
    s->k = 0U;
    s->alerted = false;
    s->pm25_c = 800;
    s->co2_c = 62000;
    s->temp_c = 2700;
    s->rh_c = 5800;
}

static void advance(fake_state_t *s, int32_t wob_c)
{
    if ((s->scen == FAKE_SCEN_COOKING) && (s->k >= 3U)) {
        s->pm25_c = (s->pm25_c < 15000) ? ((s->pm25_c * 135) / 100) : 15000;
        s->temp_c += 5;
        s->rh_c += 20;
    } else if ((s->scen == FAKE_SCEN_CROWD) && (s->k >= 3U)) {
        s->co2_c += 4000;
    } else {
        s->pm25_c = 800 + wob_c;
    }
}

static void pub_minute(const fake_state_t *s, const char *ts, fake_pub_fn pub)
{
    static const int32_t PM_BOUNDS[5]  = { 900, 3540, 5540, 12540, 22540 };
    static const int32_t CO2_BOUNDS[5] = { 79900, 100000, 150000, 200000, 500000 };
    static const char *const LEVEL_VI[6] = {
        "Tốt", "Trung bình", "Kém (nhóm nhạy cảm)", "Xấu", "Rất xấu", "Nguy hại"
    };
    char     js[JSON_MAX];
    aq_buf_t b;
    const int32_t lp = level_of(PM_BOUNDS, s->pm25_c);
    const int32_t lc = level_of(CO2_BOUNDS, s->co2_c);
    const int32_t lv = (lp > lc) ? lp : lc;

    aq_buf_init(&b, js, sizeof(js));
    put_ts(&b, ts);
    aq_buf_str(&b, ",\"level\":");
    aq_buf_i32(&b, lv);
    aq_buf_str(&b, ",\"level_name\":\"");
    aq_buf_str(&b, LEVEL_VI[lv - 1]);
    aq_buf_str(&b, "\",\"worst\":\"");
    aq_buf_str(&b, (lp >= lc) ? "pm25" : "co2");
    aq_buf_str(&b, "\",\"alert\":\"");
    aq_buf_str(&b, (lv >= 3) ? "ALERT" : "NORMAL");
    aq_buf_str(&b, "\"}");
    pub(AQ_TOPIC_STATE, js, (uint8_t)AQ_QOS_STATE, true);

    aq_buf_init(&b, js, sizeof(js));
    put_ts(&b, ts);
    aq_buf_str(&b, ",\"model\":\"forecast-demo\",\"horizon_min\":[30,60],\"pm25\":[");
    put_1dp(&b, (s->pm25_c * 11) / 10);
    aq_buf_char(&b, ',');
    put_1dp(&b, (s->pm25_c * 115) / 100);
    aq_buf_str(&b, "],\"co2\":[");
    put_0dp(&b, s->co2_c + 3000);
    aq_buf_char(&b, ',');
    put_0dp(&b, s->co2_c + 5500);
    aq_buf_str(&b, "],\"p_exceed\":{\"pm25\":");
    aq_buf_fixed(&b, (s->pm25_c > 3000) ? 80 : 10, 2U);
    aq_buf_str(&b, ",\"co2\":");
    aq_buf_fixed(&b, (s->co2_c > 90000) ? 70 : 5, 2U);
    aq_buf_str(&b, "}}");
    pub(AQ_TOPIC_FORECAST, js, (uint8_t)AQ_QOS_FORECAST, false);
}

static void pub_anomaly(fake_state_t *s, const char *ts, fake_pub_fn pub)
{
    char     js[JSON_MAX];
    aq_buf_t b;
    bool     fire = false;

    aq_buf_init(&b, js, sizeof(js));
    put_ts(&b, ts);
    if ((s->scen == FAKE_SCEN_COOKING) && (s->pm25_c > 4000)) {
        aq_buf_str(&b, ",\"model\":\"anomaly-demo\",\"score\":0.87,\"is_anomaly\":true,"
                       "\"cause\":\"nau_an\",\"cause_vi\":\"Nấu ăn / chiên rán\",\"confidence\":0.74,"
                       "\"evidence\":[\"pm25 tăng nhanh\",\"temp tăng\",\"rh tăng\"]}");
        fire = true;
    } else if ((s->scen == FAKE_SCEN_CROWD) && (s->co2_c > 110000)) {
        aq_buf_str(&b, ",\"model\":\"anomaly-demo\",\"score\":0.71,\"is_anomaly\":true,"
                       "\"cause\":\"dong_nguoi\",\"cause_vi\":\"Đông người / thiếu thông gió\",\"confidence\":0.66,"
                       "\"evidence\":[\"co2 +40 ppm/chu kỳ\",\"pm25 ổn định\"]}");
        fire = true;
    } else {
        /* chua bat thuong */
    }
    if (fire) {
        pub(AQ_TOPIC_ANOMALY, js, (uint8_t)AQ_QOS_ANOMALY, false);
        s->alerted = true;
    }
}

void fake_step(fake_state_t *s, uint32_t now_s, uint32_t per_minute, fake_pub_fn pub)
{
    char     ts[TS_MAX];
    char     js[JSON_MAX];
    aq_buf_t b;
    const uint32_t wob_u = ((s->k * 7U) % 5U) * 30U;   /* dao dong nho, tat dinh: 0..120 */
    const int32_t  wob_c = (int32_t)wob_u;

    aq_buf_init(&b, ts, sizeof(ts));
    aq_buf_iso_vn(&b, now_s);
    advance(s, wob_c);

    aq_buf_init(&b, js, sizeof(js));
    put_ts(&b, ts);
    aq_buf_str(&b, ",\"pm1\":");
    put_1dp(&b, (s->pm25_c * 7) / 10);
    aq_buf_str(&b, ",\"pm25\":");
    put_1dp(&b, s->pm25_c);
    aq_buf_str(&b, ",\"pm10\":");
    put_1dp(&b, ((s->pm25_c * 14) / 10) + wob_c);
    aq_buf_str(&b, ",\"co2\":");
    put_0dp(&b, s->co2_c + wob_c);
    aq_buf_str(&b, ",\"temp\":");
    put_1dp(&b, s->temp_c);
    aq_buf_str(&b, ",\"rh\":");
    put_1dp(&b, s->rh_c);
    aq_buf_str(&b, ",\"flags\":{\"pms_ok\":true,\"scd_ok\":true}}");
    pub(AQ_TOPIC_SENSOR_RAW, js, (uint8_t)AQ_QOS_SENSOR_RAW, false);

    if ((per_minute > 0U) && ((s->k % per_minute) == 0U)) {
        pub(AQ_TOPIC_SENSOR_MINUTE, js, (uint8_t)AQ_QOS_SENSOR_MINUTE, false);
        pub_minute(s, ts, pub);
    }
    if (!s->alerted) {
        pub_anomaly(s, ts, pub);
    }
    s->k++;
}

#ifdef ESP_PLATFORM
static void to_bus(const char *topic, const char *json, uint8_t qos, bool retain)
{
    (void)aq_bus_publish_str(AQBUS_SRC_LOCAL, topic, json, qos, retain);
}

static void fake_task(void *arg)
{
    fake_state_t s;
    const uint32_t   ms_per_tick = 1000U / (uint32_t)configTICK_RATE_HZ;
    const TickType_t period = (TickType_t)(5000U / ms_per_tick);
    (void)arg;
    fake_init(&s, "nau_an");
    for (;;) {
        fake_step(&s, aq_clock_now_s(), 12U, to_bus);   /* 12 x 5 s = 1 phut */
        vTaskDelay(period);
    }
}

/* cppcheck-suppress misra-c2012-8.7 ; DEV-11: chi goi tu main.c khi CONFIG_AQ_FAKE_SENSOR=y */
void fake_sensor_start(void)
{
    (void)xTaskCreate(fake_task, "fake_sensor", 4096U, NULL, 4U, NULL);
}
#endif
