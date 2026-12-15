/*
 * web_server.c - esp_http_server: trang tinh, /api/..., /ws
 *
 *  - Trang tinh nhung trong flash (EMBED_FILES): index.html, app.js, Chart.js.
 *  - /api/...: logic o aq_api.c (dung chung voi ban laptop, co kiem thu).
 *  - /ws   : WebSocket. Mo ket noi -> gui snapshot; moi ban tin bus -> gui moi client.
 *  - Sink cua bus chay trong task goi publish (dang giu khoa bus) -> chi dong
 *    goi vao o nho tinh roi httpd_queue_work(); viec gui do task httpd lam.
 *    Het o (16) -> bo ban tin, tang ws_dropped (khong block cam bien).
 */
#include "web_server.h"
#include <string.h>
#include "aq_bus.h"
#include "aq_wsmsg.h"
#include "mqtt_link.h"
#include "esp_attr.h"
#include "esp_http_server.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include <unistd.h>

static const char *TAG = "web";

#define WS_MAX_CLIENTS 6U
#define WS_SLOTS       16U          /* >= AQBUS_MAX_TOPICS: du cho snapshot */
#define WS_FRAME_MAX   (AQBUS_MAX_PAYLOAD + 96U)
#define RESP_MAX       (40U * 1024U)          /* /api/history 24 h ~ 30 KB */
#define BODY_MAX       512U

extern const char index_html_start[] asm("_binary_index_html_start");
extern const char index_html_end[]   asm("_binary_index_html_end");
extern const char app_js_start[]     asm("_binary_app_js_start");
extern const char app_js_end[]       asm("_binary_app_js_end");
extern const char chart_js_start[]   asm("_binary_chart_umd_min_js_start");
extern const char chart_js_end[]     asm("_binary_chart_umd_min_js_end");

typedef struct {
    bool   used;
    int    fd;           /* -1: gui moi client; >=0: chi client nay (snapshot) */
    size_t len;
    char   buf[WS_FRAME_MAX];
} ws_slot_t;

static httpd_handle_t s_srv = NULL;
static aq_api_t      *s_api = NULL;
static int            s_fd[WS_MAX_CLIENTS];
EXT_RAM_BSS_ATTR static ws_slot_t s_slot[WS_SLOTS];   /* 16 x 608 B trong PSRAM */
static uint32_t       s_dropped = 0U;
static portMUX_TYPE   s_mux = portMUX_INITIALIZER_UNLOCKED;
/* Bo dem tra loi: 1 task httpd xu ly tuan tu -> 1 bo dem du; dat trong PSRAM. */
EXT_RAM_BSS_ATTR static char s_resp[RESP_MAX];

/* ---------- danh sach client WS ---------- */
static uint32_t ws_count(void)
{
    uint32_t n = 0U;
    for (uint32_t i = 0U; i < WS_MAX_CLIENTS; i++) {
        if (s_fd[i] >= 0) {
            n++;
        }
    }
    return n;
}

static void ws_add(int fd)
{
    taskENTER_CRITICAL(&s_mux);
    for (uint32_t i = 0U; i < WS_MAX_CLIENTS; i++) {
        if (s_fd[i] < 0) {
            s_fd[i] = fd;
            break;
        }
    }
    taskEXIT_CRITICAL(&s_mux);
}

static void ws_del(int fd)
{
    taskENTER_CRITICAL(&s_mux);
    for (uint32_t i = 0U; i < WS_MAX_CLIENTS; i++) {
        if (s_fd[i] == fd) {
            s_fd[i] = -1;
        }
    }
    taskEXIT_CRITICAL(&s_mux);
}

static void on_close(httpd_handle_t hd, int fd)
{
    (void)hd;
    ws_del(fd);
    (void)close(fd);
}

/* ---------- gui khung WS (chay trong task httpd) ---------- */
static void send_one(int fd, const ws_slot_t *s)
{
    if (httpd_ws_get_fd_info(s_srv, fd) == HTTPD_WS_CLIENT_WEBSOCKET) {
        httpd_ws_frame_t f = {
            .final = true, .type = HTTPD_WS_TYPE_TEXT,
            .payload = (uint8_t *)s->buf, .len = s->len,
        };
        if (httpd_ws_send_frame_async(s_srv, fd, &f) != ESP_OK) {
            ws_del(fd);
        }
    } else {
        ws_del(fd);
    }
}

static void ws_work(void *arg)
{
    ws_slot_t *s = arg;
    if (s->fd >= 0) {
        send_one(s->fd, s);
    } else {
        for (uint32_t i = 0U; i < WS_MAX_CLIENTS; i++) {
            int fd = s_fd[i];
            if (fd >= 0) {
                send_one(fd, s);
            }
        }
    }
    taskENTER_CRITICAL(&s_mux);
    s->used = false;
    taskEXIT_CRITICAL(&s_mux);
}

static ws_slot_t *slot_take(void)
{
    ws_slot_t *hit = NULL;
    taskENTER_CRITICAL(&s_mux);
    for (uint32_t i = 0U; (i < WS_SLOTS) && (hit == NULL); i++) {
        if (!s_slot[i].used) {
            s_slot[i].used = true;
            hit = &s_slot[i];
        }
    }
    taskEXIT_CRITICAL(&s_mux);
    return hit;
}

/* Sink cua bus (id AQBUS_SRC_WS). Khong block: het o -> bo. */
static void to_ws(void *ctx, const char *topic, const char *payload,
                  size_t len, uint8_t qos, bool retain)
{
    (void)ctx;
    (void)qos;
    (void)retain;
    if ((s_srv == NULL) || (ws_count() == 0U)) {
        return;
    }
    ws_slot_t *s = slot_take();
    if (s == NULL) {
        s_dropped++;
        return;
    }
    aq_buf_t b;
    aq_buf_init(&b, s->buf, sizeof(s->buf));
    aqw_frame(&b, topic, payload, len);
    s->len = b.len;
    s->fd = -1;
    if (!aq_buf_ok(&b) || (httpd_queue_work(s_srv, ws_work, s) != ESP_OK)) {
        s->used = false;
        s_dropped++;
    }
}

/* ---------- /ws ---------- */
static esp_err_t ws_handler(httpd_req_t *req)
{
    if (req->method == HTTP_GET) {               /* bat tay xong */
        int fd = httpd_req_to_sockfd(req);
        ws_add(fd);
        /* Snapshot: gui tung topic dang giu (moi topic 1 khung) -> trang hien
         * so lieu ngay, khong phai doi chu ky 5 s tiep theo. */
        aqbus_core_t *bus = aq_bus_lock();
        for (uint32_t i = 0U; i < bus->n_slot; i++) {
            ws_slot_t *t = slot_take();
            if (t == NULL) {
                s_dropped++;
                break;
            }
            aq_buf_t b;
            aq_buf_init(&b, t->buf, sizeof(t->buf));
            aqw_frame(&b, bus->slot[i].topic, bus->slot[i].payload, bus->slot[i].len);
            t->len = b.len;
            t->fd = fd;
            if (httpd_queue_work(s_srv, ws_work, t) != ESP_OK) {
                t->used = false;
            }
        }
        aq_bus_unlock();
        return ESP_OK;
    }
    /* Trinh duyet khong gui lenh qua WS: doc va bo qua (giu dung giao thuc). */
    uint8_t          tmp[128];
    httpd_ws_frame_t f = { .payload = NULL };
    esp_err_t        rc = httpd_ws_recv_frame(req, &f, 0);
    if ((rc == ESP_OK) && (f.len > 0U) && (f.len <= sizeof(tmp))) {
        f.payload = tmp;
        rc = httpd_ws_recv_frame(req, &f, f.len);
    }
    return rc;
}

/* ---------- trang tinh ---------- */
static esp_err_t send_static(httpd_req_t *req, const char *type, const char *start, const char *end)
{
    (void)httpd_resp_set_type(req, type);
    (void)httpd_resp_set_hdr(req, "Cache-Control", "max-age=3600");
    return httpd_resp_send(req, start, end - start);
}
static esp_err_t h_index(httpd_req_t *req) { return send_static(req, "text/html; charset=utf-8", index_html_start, index_html_end); }
static esp_err_t h_app(httpd_req_t *req)   { return send_static(req, "application/javascript", app_js_start, app_js_end); }
static esp_err_t h_chart(httpd_req_t *req) { return send_static(req, "application/javascript", chart_js_start, chart_js_end); }

/* ---------- /api/... ---------- */
static const char *status_line(uint32_t st)
{
    const char *s = "500 Internal Server Error";
    if (st == 200U) { s = "200 OK"; }
    else if (st == 400U) { s = "400 Bad Request"; }
    else if (st == 404U) { s = "404 Not Found"; }
    else { /* 500 */ }
    return s;
}

static void refresh_ctx(void)
{
    s_api->uptime_s = (uint32_t)(esp_timer_get_time() / 1000000LL);
    s_api->broker_up = mqtt_link_connected();
    s_api->ws_clients = ws_count();
    s_api->ws_dropped = s_dropped;
}

static esp_err_t reply(httpd_req_t *req, uint32_t st, const aq_buf_t *b)
{
    (void)httpd_resp_set_status(req, status_line(st));
    (void)httpd_resp_set_type(req, "application/json");
    (void)httpd_resp_set_hdr(req, "Cache-Control", "no-store");
    return httpd_resp_send(req, b->data, (ssize_t)b->len);
}

/* Tach "/api/history?metric=pm25" -> path + query. */
static void split_uri(const char *uri, char *path, size_t pcap, char *query, size_t qcap)
{
    size_t i = 0U;
    while ((uri[i] != '\0') && (uri[i] != '?') && ((i + 1U) < pcap)) {
        path[i] = uri[i];
        i++;
    }
    path[i] = '\0';
    query[0] = '\0';
    if (uri[i] == '?') {
        aq_buf_t q;
        aq_buf_init(&q, query, qcap);
        aq_buf_str(&q, &uri[i + 1U]);
    }
}

static esp_err_t h_api_get(httpd_req_t *req)
{
    char     path[48];
    char     query[96];
    aq_buf_t b;
    split_uri(req->uri, path, sizeof(path), query, sizeof(query));
    aq_buf_init(&b, s_resp, sizeof(s_resp));
    (void)aq_bus_lock();
    refresh_ctx();
    uint32_t st = aq_api_get(s_api, path, query, &b);
    aq_bus_unlock();
    return reply(req, st, &b);
}

static esp_err_t h_api_post(httpd_req_t *req)
{
    char     body[BODY_MAX];
    size_t   got = 0U;
    aq_buf_t b;
    aq_buf_init(&b, s_resp, sizeof(s_resp));
    if (req->content_len >= sizeof(body)) {
        aq_buf_str(&b, "{\"error\":\"body qua lon\"}");
        return reply(req, 400U, &b);
    }
    while (got < req->content_len) {
        int r = httpd_req_recv(req, &body[got], req->content_len - got);
        if (r <= 0) {
            if (r == HTTPD_SOCK_ERR_TIMEOUT) {
                continue;
            }
            return ESP_FAIL;
        }
        got += (size_t)r;
    }
    body[got] = '\0';
    /* Publish ben trong aq_api_post -> sink chay trong luc giu khoa (dung thiet ke). */
    (void)aq_bus_lock();
    refresh_ctx();
    uint32_t st = aq_api_post(s_api, req->uri, body, got, &b);
    aq_bus_unlock();
    return reply(req, st, &b);
}

void web_server_start(aq_api_t *api)
{
    s_api = api;
    for (uint32_t i = 0U; i < WS_MAX_CLIENTS; i++) {
        s_fd[i] = -1;
    }
    httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
    cfg.max_open_sockets = WS_MAX_CLIENTS + 2;   /* + 2 cho REST */
    cfg.lru_purge_enable = true;
    cfg.close_fn = on_close;
    cfg.uri_match_fn = httpd_uri_match_wildcard;
    cfg.stack_size = 8192;
    if (httpd_start(&s_srv, &cfg) != ESP_OK) {
        ESP_LOGE(TAG, "httpd_start loi");
        return;
    }
    const httpd_uri_t uris[] = {
        { .uri = "/",                         .method = HTTP_GET,  .handler = h_index },
        { .uri = "/app.js",                   .method = HTTP_GET,  .handler = h_app },
        { .uri = "/vendor/chart.umd.min.js",  .method = HTTP_GET,  .handler = h_chart },
        { .uri = "/ws",                       .method = HTTP_GET,  .handler = ws_handler, .is_websocket = true },
        { .uri = "/api/*",                    .method = HTTP_GET,  .handler = h_api_get },
        { .uri = "/api/*",                    .method = HTTP_POST, .handler = h_api_post },
    };
    for (size_t i = 0U; i < (sizeof(uris) / sizeof(uris[0])); i++) {
        (void)httpd_register_uri_handler(s_srv, &uris[i]);
    }
    (void)aq_bus_add_sink(AQBUS_SRC_WS, to_ws, NULL);
    ESP_LOGI(TAG, "dashboard: http://airguard.local/");
}
