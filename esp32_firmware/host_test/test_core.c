/*
 * test_core.c - Kiem thu don vi phan loi aq_core tren laptop (gcc + ASan/UBSan)
 * Chay: make -C host_test test
 */
#include <stdio.h>
#include <string.h>
#include "aq_api.h"
#include "aq_buf.h"
#include "aq_bus_core.h"
#include "aq_json.h"
#include "aq_topics.h"
#include "aq_validate.h"
#include "aq_wsmsg.h"
#include "hist_ring.h"

static int g_run, g_fail;
#define CHECK(c) do { g_run++; if (!(c)) { g_fail++; printf("  FAIL %s:%d  %s\n", __FILE__, __LINE__, #c); } } while (0)
#define STR(b) ((b).data)

/* ---- sink ghi lai de kiem tra fan-out ---- */
typedef struct { int n; char last_topic[64]; char last[600]; } rec_t;
static void rec_sink(void *ctx, const char *t, const char *p, size_t len, uint8_t q, bool r)
{
    rec_t *x = ctx; (void)q; (void)r;
    x->n++;
    snprintf(x->last_topic, sizeof x->last_topic, "%s", t);
    snprintf(x->last, sizeof x->last, "%.*s", (int)len, p);
}

static uint32_t g_now = 1765800000U;
static uint32_t fake_now(void) { return g_now; }

static void test_bus(void)
{
    static aqbus_core_t bus;
    rec_t web = {0}, mqtt = {0};
    aqbus_core_init(&bus);
    CHECK(aqbus_core_add_sink(&bus, AQBUS_SRC_WEB, rec_sink, &web));
    CHECK(aqbus_core_add_sink(&bus, AQBUS_SRC_MQTT, rec_sink, &mqtt));

    CHECK(aqbus_core_publish(&bus, AQBUS_SRC_LOCAL, "aq/sensor/raw", "{\"pm25\":12}", 11, 0, false) == AQBUS_OK);
    CHECK(web.n == 1 && mqtt.n == 1);
    CHECK(strcmp(aqbus_core_find(&bus, "aq/sensor/raw")->payload, "{\"pm25\":12}") == 0);
    CHECK(aqbus_core_find(&bus, "aq/khong") == NULL);

    /* khong tra lai nguon */
    CHECK(aqbus_core_publish(&bus, AQBUS_SRC_WEB, "aq/config/profile", "{\"profile\":\"tre_em\"}", 21, 1, true) == AQBUS_OK);
    CHECK(web.n == 1 && mqtt.n == 2);
    /* vong lap: broker doi lai y het -> UNCHANGED, khong ai nhan them */
    CHECK(aqbus_core_publish(&bus, AQBUS_SRC_MQTT, "aq/config/profile", "{\"profile\":\"tre_em\"}", 21, 1, true) == AQBUS_UNCHANGED);
    CHECK(web.n == 1 && mqtt.n == 2 && bus.n_dup == 1);
    /* broker chuyen tiep truc tiep -> co retain = 0, van phai bi chan (loi tim duoc khi kiem thu tich hop) */
    CHECK(aqbus_core_publish(&bus, AQBUS_SRC_MQTT, "aq/config/profile", "{\"profile\":\"tre_em\"}", 21, 1, false) == AQBUS_UNCHANGED);
    CHECK(web.n == 1 && bus.n_dup == 2 && aqbus_core_find(&bus, "aq/config/profile")->retain);
    /* noi dung khac -> phat */
    CHECK(aqbus_core_publish(&bus, AQBUS_SRC_MQTT, "aq/config/profile", "{\"profile\":\"hen_suyen\"}", 23, 1, true) == AQBUS_OK);
    CHECK(web.n == 2 && mqtt.n == 2 && strstr(web.last, "hen_suyen") != NULL);
    /* khong retain trung van phat (vd bam OTA 2 lan) */
    CHECK(aqbus_core_publish(&bus, AQBUS_SRC_LOCAL, "aq/ota/cmd", "x", 1, 1, false) == AQBUS_OK);
    CHECK(aqbus_core_publish(&bus, AQBUS_SRC_LOCAL, "aq/ota/cmd", "x", 1, 1, false) == AQBUS_OK);
    CHECK(web.n == 4);

    /* dau vao sai */
    CHECK(aqbus_core_publish(&bus, 0, "khong/aq", "x", 1, 0, false) == AQBUS_EBADTOPIC);
    CHECK(aqbus_core_publish(&bus, 0, "aq/+/x", "x", 1, 0, false) == AQBUS_EBADTOPIC);
    CHECK(aqbus_core_publish(&bus, 0, "aq/a\"b", "x", 1, 0, false) == AQBUS_EBADTOPIC);
    CHECK(aqbus_core_publish(&bus, 0, "aq/x", NULL, 0, 0, false) == AQBUS_EBADTOPIC);
    static char big[AQBUS_MAX_PAYLOAD + 2];
    memset(big, 'a', sizeof big);
    CHECK(aqbus_core_publish(&bus, 0, "aq/x", big, AQBUS_MAX_PAYLOAD + 1U, 0, false) == AQBUS_ETOOBIG);
    CHECK(aqbus_core_publish(&bus, 0, "aq/x", big, AQBUS_MAX_PAYLOAD, 0, false) == AQBUS_OK);
    CHECK(aqbus_core_find(&bus, "aq/x")->len == AQBUS_MAX_PAYLOAD);
    CHECK(aqbus_core_publish(NULL, 0, "aq/x", "x", 1, 0, false) == AQBUS_EBADTOPIC);

    /* het cho topic */
    char t[32];
    uint32_t used = bus.n_slot;
    for (uint32_t i = used; i < AQBUS_MAX_TOPICS; i++) {
        snprintf(t, sizeof t, "aq/t%u", i);
        CHECK(aqbus_core_publish(&bus, 0, t, "1", 1, 0, false) == AQBUS_OK);
    }
    CHECK(aqbus_core_publish(&bus, 0, "aq/thua", "1", 1, 0, false) == AQBUS_EFULL);
    CHECK(aqbus_core_publish(&bus, 0, "aq/t15", "2", 1, 0, false) == AQBUS_OK);  /* topic cu van ghi duoc */
    CHECK(bus.n_drop == 6);

    /* gioi han sink */
    CHECK(aqbus_core_add_sink(&bus, 7, rec_sink, &web));
    CHECK(aqbus_core_add_sink(&bus, 8, rec_sink, &web));
    CHECK(aqbus_core_add_sink(&bus, 9, rec_sink, &web));
    CHECK(!aqbus_core_add_sink(&bus, 10, rec_sink, &web));   /* qua AQBUS_MAX_SINKS = 5 */
    CHECK(!aqbus_core_add_sink(&bus, 9, NULL, &web));
}

static void test_hist(void)
{
    static aq_hist_t h;
    char mem[256 * 1024];
    aq_buf_t b;
    aqh_init(&h);

    aq_buf_init(&b, mem, sizeof mem);
    CHECK(aqh_query(&h, "pm25", g_now, 24, &b) == 0 && strcmp(STR(b), "[]") == 0);

    aq_minute_t m = { g_now - 120U, 0, 120, 0, -35, 820U, 615U };
    aqh_push(&h, &m);
    m.ts = g_now - 120U + 30U;       /* cung phut -> ghi de, khong them diem */
    m.pm25_x10 = 125;
    aqh_push(&h, &m);
    CHECK(h.count == 1U);
    m.ts = 0U;                       /* chua co SNTP -> luu nhung khong tra ve */
    aqh_push(&h, &m);
    CHECK(h.count == 2U);
    aq_buf_init(&b, mem, sizeof mem);
    CHECK(aqh_query(&h, "pm25", g_now, 1, &b) == 1);
    CHECK(strcmp(STR(b), "[[1765799910,12.5]]") == 0);
    aq_buf_init(&b, mem, sizeof mem);
    (void)aqh_query(&h, "temp", g_now, 1, &b);
    CHECK(strcmp(STR(b), "[[1765799910,-3.5]]") == 0);
    aq_buf_init(&b, mem, sizeof mem);
    (void)aqh_query(&h, "co2", g_now, 1, &b);
    CHECK(strcmp(STR(b), "[[1765799910,820]]") == 0);
    aq_buf_init(&b, mem, sizeof mem);
    (void)aqh_query(&h, "rh", g_now, 1, &b);
    CHECK(strcmp(STR(b), "[[1765799910,61.5]]") == 0);

    /* vong tron: day 1440 + 10 phut, ban cu nhat bi ghi de */
    aqh_init(&h);
    for (uint32_t i = 0; i < AQH_CAP + 10U; i++) {
        aq_minute_t r = { g_now - (AQH_CAP + 10U - 1U - i) * 60U, 0, (int16_t)i, 0, 0, 400U, 0U };
        aqh_push(&h, &r);
    }
    CHECK(h.count == AQH_CAP);
    aq_buf_init(&b, mem, sizeof mem);
    CHECK(aqh_query(&h, "pm25", g_now, 168, &b) == AQH_CAP);
    CHECK(strncmp(STR(b), "[[", 2) == 0 && strstr(STR(b), ",1.0]") != NULL);   /* i = 10 la ban cu nhat */
    CHECK(strstr(STR(b), ",0.9]") == NULL);
    aq_buf_init(&b, mem, sizeof mem);
    CHECK(aqh_query(&h, "pm25", g_now, 1, &b) == 61);   /* 60 phut + phut hien tai */

    /* bo dem nho -> overflow, khong ghi tran */
    char small[32];
    aq_buf_init(&b, small, sizeof small);
    (void)aqh_query(&h, "pm25", g_now, 24, &b);
    CHECK(!aq_buf_ok(&b) && strlen(small) == sizeof small - 1U);
}

static void test_json_ws(void)
{
    const char *js = "{\"ts\": 5, \"profile\" : \"tre_em\", \"pm25\":12.37, \"t\":-3.5, \"ok\":true, \"no\":false}";
    size_t n = strlen(js);
    char s[16];
    int32_t v = 0;
    bool f = false;
    CHECK(aqj_str(js, n, "profile", s, sizeof s) && strcmp(s, "tre_em") == 0);
    CHECK(!aqj_str(js, n, "profile", s, 4));      /* khong du cho */
    CHECK(!aqj_str(js, n, "pm25", s, sizeof s));  /* khong phai chuoi */
    CHECK(!aqj_str(js, n, "khong", s, sizeof s));
    CHECK(aqj_x10(js, n, "pm25", &v) && v == 123);
    CHECK(aqj_x10(js, n, "t", &v) && v == -35);
    CHECK(aqj_x10(js, n, "ts", &v) && v == 50);
    CHECK(!aqj_x10(js, n, "profile", &v));
    CHECK(aqj_bool(js, n, "ok", &f) && f);
    CHECK(aqj_bool(js, n, "no", &f) && !f);
    CHECK(!aqj_bool(js, n, "ts", &f));
    CHECK(!aqj_str("{\"a\":\"x\\\"y\"}", 12, "a", s, sizeof s));   /* co '\\' -> tu choi */
    CHECK(!aqj_str("{\"a\":\"xy", 8, "a", s, sizeof s));            /* thieu '"' dong */

    char mem[512];
    aq_buf_t b;
    aq_buf_init(&b, mem, sizeof mem);
    aqw_frame(&b, "aq/state", "{\"level\":2}", 11);
    CHECK(strcmp(mem, "{\"topic\":\"aq/state\",\"data\":{\"level\":2}}") == 0);
    aq_buf_init(&b, mem, sizeof mem);
    aqw_frame(&b, "aq/sys/x", "on\"li\\ne\n", 9);
    CHECK(strcmp(mem, "{\"topic\":\"aq/sys/x\",\"data\":\"on\\\"li\\\\ne\"}") == 0);

    static aqbus_core_t bus;
    aqbus_core_init(&bus);
    (void)aqbus_core_publish(&bus, 0, "aq/state", "{\"level\":2}", 11, 1, true);
    (void)aqbus_core_publish(&bus, 0, "aq/sys/a", "{\"status\":\"online\"}", 19, 1, true);
    aq_buf_init(&b, mem, sizeof mem);
    aqw_snapshot(&b, &bus, true);
    CHECK(strcmp(mem, "{\"topics\":{\"aq/state\":{\"level\":2},\"aq/sys/a\":{\"status\":\"online\"}},\"broker\":true}") == 0);
}

static void test_api(void)
{
    static aqbus_core_t bus;
    static aq_hist_t hist;
    static aq_events_t ev;
    static char mem[64 * 1024];
    aq_buf_t b;
    rec_t mq = {0};
    aq_api_t a = { &bus, &hist, &ev, fake_now, 42U, false, 1U, 0U };
    aqbus_core_init(&bus);
    aqh_init(&hist);
    aqe_init(&ev);
    CHECK(aqbus_core_add_sink(&bus, AQBUS_SRC_STORE, aq_api_sink, &a));
    CHECK(aqbus_core_add_sink(&bus, AQBUS_SRC_MQTT, rec_sink, &mq));

#define GET(p, q) (aq_buf_init(&b, mem, sizeof mem), aq_api_get(&a, p, q, &b))
#define POST(p, s) (aq_buf_init(&b, mem, sizeof mem), aq_api_post(&a, p, s, strlen(s), &b))

    CHECK(GET("/api/profile", NULL) == 200 && strstr(mem, "\"profile\":\"binh_thuong\"") && strstr(mem, "\"hen_suyen\""));
    CHECK(POST("/api/profile", "{\"profile\":\"tre_em\"}") == 200 && strstr(mem, "\"published\":true"));
    CHECK(mq.n == 1 && strcmp(mq.last_topic, AQ_TOPIC_PROFILE) == 0 && strstr(mq.last, "\"source\":\"web\""));
    CHECK(GET("/api/profile", NULL) == 200 && strstr(mem, "\"profile\":\"tre_em\""));
    /* broker doi lai -> UNCHANGED, khong gui ra broker lan nua */
    char echo[600];
    snprintf(echo, sizeof echo, "%s", mq.last);
    CHECK(aqbus_core_publish(&bus, AQBUS_SRC_MQTT, AQ_TOPIC_PROFILE, echo, strlen(echo), 1, true) == AQBUS_UNCHANGED);
    CHECK(mq.n == 1);
    CHECK(POST("/api/profile", "{\"profile\":\"tre_em\"}") == 200);   /* cung giay, cung noi dung -> van 200 */
    CHECK(POST("/api/profile", "{\"profile\":\"admin\"}") == 400);
    CHECK(POST("/api/profile", "khong phai json") == 400);
    CHECK(POST("/api/ota/check", "") == 200 && strcmp(mq.last_topic, AQ_TOPIC_OTA_CMD) == 0);
    CHECK(POST("/api/khong", "") == 404);

    /* lich su qua sink */
    const char *mi = "{\"ts\":\"2025-12-15T10:00:00+07:00\",\"pm1\":8.1,\"pm25\":12.5,\"pm10\":20,\"co2\":812,\"temp\":27.4,\"rh\":61.2}";
    CHECK(aqbus_core_publish(&bus, AQBUS_SRC_LOCAL, AQ_TOPIC_SENSOR_MINUTE, mi, strlen(mi), 1, false) == AQBUS_OK);
    CHECK(hist.count == 1 && hist.rec[0].co2 == 812U && hist.rec[0].pm25_x10 == 125);
    CHECK(GET("/api/history", "metric=co2&hours=2") == 200);
    CHECK(strcmp(mem, "{\"metric\":\"co2\",\"points\":[[1765800000,812]]}") == 0);
    CHECK(GET("/api/history", "hours=2&metric=pm25") == 200 && strstr(mem, "12.5"));
    CHECK(GET("/api/history", "metric=pm25") == 200);                 /* mac dinh 24 h */
    CHECK(GET("/api/history", "metric=xx") == 400);
    CHECK(GET("/api/history", NULL) == 400);
    CHECK(GET("/api/history", "metric=pm25&hours=0") == 400);
    CHECK(GET("/api/history", "metric=pm25&hours=169") == 400);
    CHECK(GET("/api/history", "metric=pm25&hours=1x") == 400);
    CHECK(GET("/api/history", "metric=pm25555555") == 400);           /* bi cat -> sai */

    /* su kien bat thuong + phan hoi */
    const char *an = "{\"ts\":\"2025-12-15T10:01:00+07:00\",\"cause\":\"cooking\",\"score\":0.91}";
    CHECK(aqbus_core_publish(&bus, AQBUS_SRC_LOCAL, AQ_TOPIC_ANOMALY, an, strlen(an), 1, false) == AQBUS_OK);
    CHECK(aqbus_core_publish(&bus, AQBUS_SRC_LOCAL, AQ_TOPIC_ANOMALY, "khong json", 10, 1, false) == AQBUS_OK);
    CHECK(ev.count == 1);
    CHECK(GET("/api/anomalies", "limit=50") == 200 && strstr(mem, "{\"events\":[{\"id\":1,\"feedback\":null,\"ts\":"));
    CHECK(POST("/api/anomalies/feedback", "{\"id\":1,\"correct\":false}") == 200);
    CHECK(GET("/api/anomalies", NULL) == 200 && strstr(mem, "\"feedback\":false"));
    CHECK(POST("/api/anomalies/feedback", "{\"id\":9,\"correct\":true}") == 404);
    CHECK(POST("/api/anomalies/feedback", "{\"id\":1}") == 400);
    for (int i = 0; i < 20; i++) {
        (void)aqbus_core_publish(&bus, 0, AQ_TOPIC_ANOMALY, an, strlen(an), 1, false);
    }
    CHECK(ev.count == AQE_CAP && GET("/api/anomalies", NULL) == 200 && strstr(mem, "{\"id\":21,"));
    CHECK(strstr(mem, "\"id\":5,") == NULL && strstr(mem, "\"id\":6,") != NULL);

    CHECK(GET("/api/health", NULL) == 200 && strstr(mem, "\"broker\":false,\"uptime_s\":42,\"ws_clients\":1"));
    CHECK(GET("/api/latest", NULL) == 200 && strstr(mem, "\"aq/config/profile\":{") && strstr(mem, "\"broker\":false}"));
    CHECK(GET("/api/khong", NULL) == 404);

    /* bo dem tra loi qua nho -> 500, khong tran */
    char tiny[24];
    aq_buf_init(&b, tiny, sizeof tiny);
    CHECK(aq_api_get(&a, "/api/latest", NULL, &b) == 500 && strstr(tiny, "error"));

    char q[8];
    CHECK(aq_query_get("a=1&metric=co2", "metric", q, sizeof q) && strcmp(q, "co2") == 0);
    CHECK(!aq_query_get("xmetric=co2", "metric", q, sizeof q));
    CHECK(!aq_query_get(NULL, "metric", q, sizeof q));
}

/* Dinh dang so co dinh va thoi gian ISO (thay snprintf/strftime). Gia tri
 * ky vong doi chieu voi Python datetime, mui gio +07:00. */
static void test_fmt(void)
{
    char m[40];
    aq_buf_t b;
    static const struct { int32_t v; uint32_t d; const char *s; } FX[] = {
        { 123, 1U, "12.3" }, { -5, 2U, "-0.05" }, { 80, 2U, "0.80" }, { 0, 1U, "0.0" },
        { 42, 0U, "42" }, { -2147483647 - 1, 1U, "-214748364.8" }, { 7, 3U, "0.007" },
    };
    for (size_t i = 0U; i < sizeof FX / sizeof FX[0]; i++) {
        aq_buf_init(&b, m, sizeof m);
        aq_buf_fixed(&b, FX[i].v, FX[i].d);
        CHECK(strcmp(m, FX[i].s) == 0);
    }
    static const struct { uint32_t e; const char *s; } TS[] = {
        { 0U,          "1970-01-01T07:00:00+07:00" },
        { 1700000000U, "2023-11-15T05:13:20+07:00" },
        { 951782400U,  "2000-02-29T07:00:00+07:00" },   /* nam nhuan chia het 400 */
        { 1709251199U, "2024-03-01T06:59:59+07:00" },   /* qua 29/02 sang thang 3 */
        { 4294967295U, "2106-02-07T13:28:15+07:00" },   /* bien tren uint32 */
    };
    for (size_t i = 0U; i < sizeof TS / sizeof TS[0]; i++) {
        aq_buf_init(&b, m, sizeof m);
        aq_buf_iso_vn(&b, TS[i].e);
        CHECK(strcmp(m, TS[i].s) == 0);
    }
    char sm[10];                                   /* thieu cho: cat, bao overflow */
    aq_buf_init(&b, sm, sizeof sm);
    aq_buf_iso_vn(&b, 0U);
    CHECK(!aq_buf_ok(&b) && strlen(sm) == 9U);
}

int main(void)
{
    test_fmt();
    test_bus();
    test_hist();
    test_json_ws();
    test_api();
    printf("aq_core host test: %d/%d dat\n", g_run - g_fail, g_run);
    return g_fail != 0;
}
