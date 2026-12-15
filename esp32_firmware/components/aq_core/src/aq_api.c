/*
 * aq_api.c - Cac duong REST dung chung cho ESP32 va laptop (MISRA C:2012)
 */
#include "aq_api.h"
#include "aq_json.h"
#include "aq_topics.h"
#include "aq_validate.h"
#include "aq_wsmsg.h"

#define HTTP_OK          200U
#define HTTP_BAD_REQUEST 400U
#define HTTP_NOT_FOUND   404U
#define HTTP_ERROR       500U

#define PROFILE_DEFAULT "binh_thuong"

void aqe_init(aq_events_t *e)
{
    if (e != NULL) {
        e->head = 0U;
        e->count = 0U;
        e->next_id = 1U;
    }
}

static void events_push(aq_events_t *e, const char *payload, size_t len)
{
    /* Chi nhan doi tuong JSON "{...}" de con ghep them id/feedback. */
    if ((len >= 2U) && (len <= AQBUS_MAX_PAYLOAD) && (payload[0] == '{')) {
        aq_event_t *v = &e->ev[e->head];
        v->id = e->next_id;
        v->fb = -1;
        v->len = len;
        for (size_t i = 0U; i < len; i++) {
            v->payload[i] = payload[i];
        }
        v->payload[len] = '\0';
        e->next_id++;
        e->head = (e->head + 1U) % AQE_CAP;
        if (e->count < AQE_CAP) {
            e->count++;
        }
    }
}

static void hist_push(aq_api_t *a, const char *p, size_t len)
{
    aq_minute_t m = { 0U, 0, 0, 0, 0, 0U, 0U };
    int32_t     v = 0;
    m.ts = (a->now != NULL) ? a->now() : 0U;
    if (aqj_x10(p, len, "pm1", &v))  { m.pm1_x10 = (int16_t)v; }
    if (aqj_x10(p, len, "pm25", &v)) { m.pm25_x10 = (int16_t)v; }
    if (aqj_x10(p, len, "pm10", &v)) { m.pm10_x10 = (int16_t)v; }
    if (aqj_x10(p, len, "temp", &v)) { m.temp_x10 = (int16_t)v; }
    if (aqj_x10(p, len, "co2", &v) && (v >= 0))  {
        int32_t ppm = v / 10;
        m.co2 = (uint16_t)ppm;
    }
    if (aqj_x10(p, len, "rh", &v) && (v >= 0))   { m.rh_x10 = (uint16_t)v; }
    aqh_push(a->hist, &m);
}

void aq_api_sink(void *ctx, const char *topic, const char *payload,
                 size_t len, uint8_t qos, bool retain)
{
    aq_api_t *a = (aq_api_t *)ctx;
    (void)qos;
    (void)retain;
    if (aq_streq(topic, AQ_TOPIC_SENSOR_MINUTE)) {
        hist_push(a, payload, len);
    } else if (aq_streq(topic, AQ_TOPIC_ANOMALY)) {
        events_push(a->events, payload, len);
    } else {
        /* topic khac: khong luu */
    }
}

bool aq_query_get(const char *query, const char *key, char *out, size_t cap)
{
    bool ok = false;
    if ((query != NULL) && (cap > 0U)) {
        size_t klen = aq_strnlen(key, 32U);
        size_t qlen = aq_strnlen(query, 256U);
        size_t i = 0U;
        while ((i < qlen) && !ok) {
            bool same = ((i + klen) < qlen) && (query[i + klen] == '=');
            for (size_t k = 0U; (k < klen) && same; k++) {
                same = (query[i + k] == key[k]);
            }
            if (same) {
                size_t j = i + klen + 1U;
                size_t n = 0U;
                while ((j < qlen) && (query[j] != '&') && ((n + 1U) < cap)) {
                    out[n] = query[j];
                    n++;
                    j++;
                }
                out[n] = '\0';
                ok = (j >= qlen) || (query[j] == '&');   /* bi cat -> sai */
            }
            while ((i < qlen) && (query[i] != '&')) {
                i++;
            }
            i++;   /* bo qua '&' */
        }
    }
    return ok;
}

static void err(aq_buf_t *out, const char *msg)
{
    aq_buf_str(out, "{\"error\":\"");
    aq_buf_str(out, msg);
    aq_buf_str(out, "\"}");
}

/* Profile hien hanh = ban retain cua aq/config/profile tren bus. */
static const char *current_profile(const aq_api_t *a)
{
    const char         *name = PROFILE_DEFAULT;
    const aqbus_slot_t *s = aqbus_core_find(a->bus, AQ_TOPIC_PROFILE);
    char                tmp[24];
    if ((s != NULL) && aqj_str(s->payload, s->len, "profile", tmp, sizeof(tmp))) {
        const char *ok = aqv_profile(tmp);
        if (ok != NULL) {
            name = ok;      /* con tro toi hang chuoi trong bang trang */
        }
    }
    return name;
}

static uint32_t get_history(const aq_api_t *a, const char *query, aq_buf_t *out)
{
    uint32_t    st = HTTP_OK;
    char        mbuf[8];
    char        hbuf[8];
    uint32_t    hours = 24U;
    const char *metric = NULL;

    if (aq_query_get(query, "metric", mbuf, sizeof(mbuf))) {
        metric = aqv_metric(mbuf);
    }
    if (metric == NULL) {
        err(out, "metric khong hop le");
        st = HTTP_BAD_REQUEST;
    } else if (aq_query_get(query, "hours", hbuf, sizeof(hbuf))
               && !aqv_parse_u32(hbuf, AQV_HOURS_MIN, AQV_HOURS_MAX, &hours)) {
        err(out, "hours phai 1..168");
        st = HTTP_BAD_REQUEST;
    } else {
        uint32_t now = (a->now != NULL) ? a->now() : 0U;
        aq_buf_str(out, "{\"metric\":\"");
        aq_buf_str(out, metric);
        aq_buf_str(out, "\",\"points\":");
        (void)aqh_query(a->hist, metric, now, hours, out);
        aq_buf_char(out, '}');
    }
    return st;
}

static void get_anomalies(const aq_api_t *a, aq_buf_t *out)
{
    const aq_events_t *e = a->events;
    aq_buf_str(out, "{\"events\":[");
    for (uint32_t k = 0U; k < e->count; k++) {
        /* moi nhat truoc */
        const aq_event_t *v = &e->ev[(e->head + AQE_CAP - 1U - k) % AQE_CAP];
        if (k > 0U) {
            aq_buf_char(out, ',');
        }
        aq_buf_str(out, "{\"id\":");
        aq_buf_u32(out, v->id, 1U);
        aq_buf_str(out, ",\"feedback\":");
        aq_buf_str(out, (v->fb < 0) ? "null" : ((v->fb > 0) ? "true" : "false"));
        if (v->len > 2U) {
            aq_buf_char(out, ',');
        }
        aq_buf_mem(out, &v->payload[1], v->len - 1U);   /* bo '{' dau */
    }
    aq_buf_str(out, "]}");
}

static void get_profile(const aq_api_t *a, aq_buf_t *out)
{
    aq_buf_str(out, "{\"profile\":\"");
    aq_buf_str(out, current_profile(a));
    aq_buf_str(out, "\",\"allowed\":[");
    for (uint32_t i = 0U; i < aqv_profile_count(); i++) {
        if (i > 0U) {
            aq_buf_char(out, ',');
        }
        aq_buf_char(out, '"');
        aq_buf_str(out, aqv_profile_at(i));
        aq_buf_char(out, '"');
    }
    aq_buf_str(out, "]}");
}

static void get_health(const aq_api_t *a, aq_buf_t *out)
{
    aq_buf_str(out, "{\"broker\":");
    aq_buf_str(out, a->broker_up ? "true" : "false");
    aq_buf_str(out, ",\"uptime_s\":");
    aq_buf_u32(out, a->uptime_s, 1U);
    aq_buf_str(out, ",\"ws_clients\":");
    aq_buf_u32(out, a->ws_clients, 1U);
    aq_buf_str(out, ",\"ws_dropped\":");
    aq_buf_u32(out, a->ws_dropped, 1U);
    aq_buf_str(out, ",\"bus_pub\":");
    aq_buf_u32(out, a->bus->n_pub, 1U);
    aq_buf_str(out, ",\"bus_drop\":");
    aq_buf_u32(out, a->bus->n_drop, 1U);
    aq_buf_str(out, ",\"bus_dup\":");
    aq_buf_u32(out, a->bus->n_dup, 1U);
    aq_buf_str(out, ",\"hist_points\":");
    aq_buf_u32(out, a->hist->count, 1U);
    aq_buf_char(out, '}');
}

uint32_t aq_api_get(const aq_api_t *a, const char *path, const char *query, aq_buf_t *out)
{
    uint32_t st = HTTP_OK;
    if (aq_streq(path, "/api/latest")) {
        aqw_snapshot(out, a->bus, a->broker_up);
    } else if (aq_streq(path, "/api/health")) {
        get_health(a, out);
    } else if (aq_streq(path, "/api/history")) {
        st = get_history(a, query, out);
    } else if (aq_streq(path, "/api/anomalies")) {
        get_anomalies(a, out);
    } else if (aq_streq(path, "/api/profile")) {
        get_profile(a, out);
    } else {
        err(out, "khong co duong dan");
        st = HTTP_NOT_FOUND;
    }
    if ((st == HTTP_OK) && !aq_buf_ok(out)) {
        out->len = 0U;
        out->overflow = false;
        err(out, "bo dem day");
        st = HTTP_ERROR;
    }
    return st;
}

static uint32_t post_profile(aq_api_t *a, const char *body, size_t len, aq_buf_t *out)
{
    uint32_t    st = HTTP_OK;
    char        name[24];
    const char *p = NULL;
    if (aqj_str(body, len, "profile", name, sizeof(name))) {
        p = aqv_profile(name);
    }
    if (p == NULL) {
        err(out, "profile khong hop le");
        st = HTTP_BAD_REQUEST;
    } else {
        char     msg[96];
        aq_buf_t m;
        aq_buf_init(&m, msg, sizeof(msg));
        aq_buf_str(&m, "{\"ts\":");
        aq_buf_u32(&m, (a->now != NULL) ? a->now() : 0U, 1U);
        aq_buf_str(&m, ",\"profile\":\"");
        aq_buf_str(&m, p);
        aq_buf_str(&m, "\",\"source\":\"web\"}");
        aqbus_rc_t rc = aqbus_core_publish(a->bus, AQBUS_SRC_WEB, AQ_TOPIC_PROFILE,
                                           msg, m.len, (uint8_t)AQ_QOS_PROFILE, true);
        if ((rc == AQBUS_OK) || (rc == AQBUS_UNCHANGED)) {
            aq_buf_str(out, "{\"profile\":\"");
            aq_buf_str(out, p);
            aq_buf_str(out, "\",\"published\":true}");
        } else {
            err(out, "bus tu choi");
            st = HTTP_ERROR;
        }
    }
    return st;
}

static uint32_t post_feedback(aq_api_t *a, const char *body, size_t len, aq_buf_t *out)
{
    uint32_t st = HTTP_NOT_FOUND;
    int32_t  id10 = 0;
    bool     ok = false;
    if (aqj_x10(body, len, "id", &id10) && (id10 > 0) && aqj_bool(body, len, "correct", &ok)) {
        uint32_t id = (uint32_t)id10 / 10U;
        for (uint32_t k = 0U; k < a->events->count; k++) {
            aq_event_t *v = &a->events->ev[k];
            if (v->id == id) {
                v->fb = ok ? (int8_t)1 : (int8_t)0;
                st = HTTP_OK;
            }
        }
        if (st == HTTP_OK) {
            aq_buf_str(out, "{\"ok\":true}");
        } else {
            err(out, "khong co su kien");
        }
    } else {
        err(out, "body khong hop le");
        st = HTTP_BAD_REQUEST;
    }
    return st;
}

uint32_t aq_api_post(aq_api_t *a, const char *path, const char *body, size_t len, aq_buf_t *out)
{
    uint32_t st = HTTP_OK;
    if (aq_streq(path, "/api/profile")) {
        st = post_profile(a, body, len, out);
    } else if (aq_streq(path, "/api/anomalies/feedback")) {
        st = post_feedback(a, body, len, out);
    } else if (aq_streq(path, "/api/ota/check")) {
        static const char CMD[] = "{\"cmd\":\"check\",\"source\":\"web\"}";
        (void)aqbus_core_publish(a->bus, AQBUS_SRC_WEB, AQ_TOPIC_OTA_CMD, CMD,
                                 sizeof(CMD) - 1U, (uint8_t)AQ_QOS_OTA_CMD, false);
        aq_buf_str(out, "{\"queued\":true}");
    } else {
        err(out, "khong co duong dan");
        st = HTTP_NOT_FOUND;
    }
    return st;
}
