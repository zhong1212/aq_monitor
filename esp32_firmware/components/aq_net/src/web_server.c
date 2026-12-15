/*
 * web_server.c - esp_http_server: trang tinh, /api/..., /ws (MISRA C:2012)
 *
 *  - Trang tinh: mang C sinh luc build (web_assets.c), khong dung asm.
 *  - /api/...: logic o aq_api.c (dung chung voi ban laptop, co kiem thu).
 *  - /ws: WebSocket. Mo ket noi -> gui snapshot; moi ban tin bus -> gui moi client.
 *  - Sink cua bus chay trong task goi publish (dang giu khoa bus) -> chi dong
 *    goi vao o nho tinh roi httpd_queue_work(); viec gui do task httpd lam.
 *    Het o (16) -> bo ban tin, tang ws_dropped (khong chan task cam bien).
 */
#include "web_server.h"
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "aq_buf.h"
#include "aq_bus.h"
#include "aq_log.h"
#include "aq_wsmsg.h"
#include "esp_attr.h"
#include "esp_http_server.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "mqtt_link.h"
#include "web_assets.h"
#include <unistd.h>

#define WS_MAX_CLIENTS 6U
#define WS_SLOTS       16U                     /* >= AQBUS_MAX_TOPICS: du cho snapshot */
#define WS_FRAME_MAX   (AQBUS_MAX_PAYLOAD + 96U)
#define RESP_MAX       (40U * 1024U)            /* /api/history 24 h ~ 30 KB */
#define BODY_MAX       512U
#define FD_NONE        (-1)

typedef struct {
    bool   used;
    int    fd;             /* FD_NONE: gui moi client; >= 0: chi client nay */
    size_t len;
    char   buf[WS_FRAME_MAX];
} ws_slot_t;

static httpd_handle_t  s_srv = NULL;
static aq_api_t       *s_web_api = NULL;
static int             s_fd[WS_MAX_CLIENTS];
static uint32_t        s_dropped = 0U;
static portMUX_TYPE    s_web_mux;              /* khoi tao trong web_server_start */
/* Bo dem tra loi trong PSRAM: task httpd xu ly request tuan tu nen mot bo dem la du. */
EXT_RAM_BSS_ATTR static char      s_resp[RESP_MAX];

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
    bool done = false;
    taskENTER_CRITICAL(&s_web_mux);
    for (uint32_t i = 0U; (i < WS_MAX_CLIENTS) && (!done); i++) {
        if (s_fd[i] < 0) {
            s_fd[i] = fd;
            done = true;
        }
    }
    taskEXIT_CRITICAL(&s_web_mux);
}

static void ws_del(int fd)
{
    taskENTER_CRITICAL(&s_web_mux);
    for (uint32_t i = 0U; i < WS_MAX_CLIENTS; i++) {
        if (s_fd[i] == fd) {
            s_fd[i] = FD_NONE;
        }
    }
    taskEXIT_CRITICAL(&s_web_mux);
}

/* close_fn cua httpd: client dong -> xoa khoi danh sach. Khi dat close_fn,
 * ham nay phai tu dong socket (tai lieu esp_http_server). */
static void on_close(httpd_handle_t hd, int fd)
{
    (void)hd;
    ws_del(fd);
    (void)close(fd);
}

/* ---------- gui khung WS (chay trong task httpd) ---------- */
static void send_one(int fd, ws_slot_t *s)
{
    if (httpd_ws_get_fd_info(s_srv, fd) == HTTPD_WS_CLIENT_WEBSOCKET) {
        httpd_ws_frame_t f = {
            .final = true,
            .fragmented = false,
            .type = HTTPD_WS_TYPE_TEXT,
            .payload = (uint8_t *)s->buf,
            .len = s->len,
        };
        if (httpd_ws_send_frame_async(s_srv, fd, &f) != ESP_OK) {
            ws_del(fd);
        }
    } else {
        ws_del(fd);
    }
}

static void slot_free(ws_slot_t *s)
{
    taskENTER_CRITICAL(&s_web_mux);
    s->used = false;
    taskEXIT_CRITICAL(&s_web_mux);
}

/* Ham work cua httpd: arg la con tro o da dang ky trong httpd_queue_work. */
static void ws_work(void *arg)
{
    /* cppcheck-suppress misra-c2012-11.5 ; DEV-07: void* cua httpd_queue_work */
    ws_slot_t *s = (ws_slot_t *)arg;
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
    slot_free(s);
}

static ws_slot_t *slot_take(void)
{
    /* 16 x 608 B dat trong PSRAM; chi ham nay cap phat o (Rule 8.9). */
    EXT_RAM_BSS_ATTR static ws_slot_t slots[WS_SLOTS];
    ws_slot_t *hit = NULL;
    taskENTER_CRITICAL(&s_web_mux);
    for (uint32_t i = 0U; (i < WS_SLOTS) && (hit == NULL); i++) {
        if (!slots[i].used) {
            slots[i].used = true;
            hit = &slots[i];
        }
    }
    taskEXIT_CRITICAL(&s_web_mux);
    return hit;
}

/* Dong goi 1 khung va xep hang gui. fd = FD_NONE: moi client. */
static void queue_frame(int fd, const char *topic, const char *payload, size_t len)
{
    ws_slot_t *s = slot_take();
    if (s == NULL) {
        s_dropped++;
    } else {
        aq_buf_t b;
        aq_buf_init(&b, s->buf, sizeof(s->buf));
        aqw_frame(&b, topic, payload, len);
        s->len = b.len;
        s->fd = fd;
        if ((!aq_buf_ok(&b)) || (httpd_queue_work(s_srv, ws_work, s) != ESP_OK)) {
            slot_free(s);
            s_dropped++;
        }
    }
}

/* Sink cua bus (id AQBUS_SRC_WS). Khong chan: het o -> bo. */
static void to_ws(void *ctx, const char *topic, const char *payload,
                  size_t len, uint8_t qos, bool retain)
{
    (void)ctx;
    (void)qos;
    (void)retain;
    if ((s_srv != NULL) && (ws_count() > 0U)) {
        queue_frame(FD_NONE, topic, payload, len);
    }
}

/* ---------- /ws ---------- */
static esp_err_t ws_handler(httpd_req_t *req)
{
    esp_err_t rc = ESP_OK;
    if (req->method == (int)HTTP_GET) {
        /* Bat tay xong: ghi nhan client, gui tung topic dang giu (snapshot)
         * de trang co so lieu ngay, khong doi chu ky 5 s. */
        int fd = httpd_req_to_sockfd(req);
        ws_add(fd);
        const aqbus_core_t *bus = aq_bus_lock();
        for (uint32_t i = 0U; i < bus->n_slot; i++) {
            queue_frame(fd, bus->slot[i].topic, bus->slot[i].payload, bus->slot[i].len);
        }
        aq_bus_unlock();
    } else {
        /* Trinh duyet khong gui lenh qua WS: doc va bo qua (giu dung giao thuc). */
        uint8_t          tmp[128];
        httpd_ws_frame_t f = {
            .final = true, .fragmented = false, .type = HTTPD_WS_TYPE_TEXT,
            .payload = NULL, .len = 0U,
        };
        rc = httpd_ws_recv_frame(req, &f, 0U);
        if ((rc == ESP_OK) && (f.len > 0U) && (f.len <= sizeof(tmp))) {
            f.payload = tmp;
            rc = httpd_ws_recv_frame(req, &f, f.len);
        }
    }
    return rc;
}

/* ---------- trang tinh ---------- */
static esp_err_t send_static(httpd_req_t *req, const char *type, const aq_web_asset_t *a)
{
    (void)httpd_resp_set_type(req, type);
    (void)httpd_resp_set_hdr(req, "Cache-Control", "max-age=3600");
    /* httpd_resp_send nhan const char*: cung bieu dien byte, chi doi kieu con tro. */
    return httpd_resp_send(req, (const char *)a->data, (ssize_t)a->len);
}

static esp_err_t h_index(httpd_req_t *req)
{
    return send_static(req, "text/html; charset=utf-8", &aq_web_index);
}

static esp_err_t h_app(httpd_req_t *req)
{
    return send_static(req, "application/javascript", &aq_web_app);
}

static esp_err_t h_chart(httpd_req_t *req)
{
    return send_static(req, "application/javascript", &aq_web_chart);
}

/* ---------- /api/... ---------- */
static const char *status_line(uint32_t st)
{
    const char *s = "500 Internal Server Error";
    if (st == 200U) {
        s = "200 OK";
    } else if (st == 400U) {
        s = "400 Bad Request";
    } else if (st == 404U) {
        s = "404 Not Found";
    } else {
        /* giu 500 */
    }
    return s;
}

static void refresh_ctx(void)
{
    int64_t up = esp_timer_get_time() / 1000000LL;
    s_web_api->uptime_s = (uint32_t)up;
    s_web_api->broker_up = mqtt_link_connected();
    s_web_api->ws_clients = ws_count();
    s_web_api->ws_dropped = s_dropped;
}

static esp_err_t reply(httpd_req_t *req, uint32_t st, const aq_buf_t *b)
{
    (void)httpd_resp_set_status(req, status_line(st));
    (void)httpd_resp_set_type(req, "application/json");
    (void)httpd_resp_set_hdr(req, "Cache-Control", "no-store");
    return httpd_resp_send(req, b->data, (ssize_t)b->len);
}

/* Tach "/api/history?metric=pm25" -> path + query (ca hai luon ket thuc '\0'). */
static void split_uri(const char *uri, char *path, size_t pcap, char *query, size_t qcap)
{
    aq_buf_t p;
    aq_buf_t q;
    size_t   i = 0U;
    aq_buf_init(&p, path, pcap);
    aq_buf_init(&q, query, qcap);
    while ((uri[i] != '\0') && (uri[i] != '?')) {
        aq_buf_char(&p, uri[i]);
        i++;
    }
    if (uri[i] == '?') {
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
    uint32_t st = aq_api_get(s_web_api, path, query, &b);
    aq_bus_unlock();
    return reply(req, st, &b);
}

/* Doc tron body (<= BODY_MAX - 1 byte). Tra ve false neu loi socket. */
static bool read_body(httpd_req_t *req, char *body, size_t *got)
{
    bool   ok = true;
    size_t n = 0U;
    while ((n < req->content_len) && ok) {
        int r = httpd_req_recv(req, &body[n], req->content_len - n);
        if (r > 0) {
            n += (size_t)r;
        } else if (r != HTTPD_SOCK_ERR_TIMEOUT) {
            ok = false;
        } else {
            /* het thoi gian cho: doc tiep */
        }
    }
    body[n] = '\0';
    *got = n;
    return ok;
}

static esp_err_t h_api_post(httpd_req_t *req)
{
    char      body[BODY_MAX];
    size_t    got = 0U;
    aq_buf_t  b;
    esp_err_t rc;
    aq_buf_init(&b, s_resp, sizeof(s_resp));
    if (req->content_len >= sizeof(body)) {
        aq_buf_str(&b, "{\"error\":\"body qua lon\"}");
        rc = reply(req, 400U, &b);
    } else if (!read_body(req, body, &got)) {
        rc = ESP_FAIL;
    } else {
        /* Publish ben trong aq_api_post -> sink chay trong luc giu khoa (dung thiet ke). */
        (void)aq_bus_lock();
        refresh_ctx();
        uint32_t st = aq_api_post(s_web_api, req->uri, body, got, &b);
        aq_bus_unlock();
        rc = reply(req, st, &b);
    }
    return rc;
}

static void register_uri(const char *uri, httpd_method_t m, esp_err_t (*fn)(httpd_req_t *), bool ws)
{
    const httpd_uri_t u = {
        .uri = uri, .method = m, .handler = fn, .user_ctx = NULL,
        .is_websocket = ws, .handle_ws_control_frames = false, .supported_subprotocol = NULL,
    };
    (void)httpd_register_uri_handler(s_srv, &u);
}

void web_server_start(aq_api_t *api)
{
    const uint32_t n_sock = WS_MAX_CLIENTS + 2U;   /* + 2 cho REST */
    s_web_api = api;
    portMUX_INITIALIZE(&s_web_mux);
    for (uint32_t i = 0U; i < WS_MAX_CLIENTS; i++) {
        s_fd[i] = FD_NONE;
    }
    /* DEV-09: macro cau hinh mac dinh cua ESP-IDF (hang so khong hau to U, tskNO_AFFINITY). */
    /* cppcheck-suppress [misra-c2012-10.1, misra-c2012-10.4, misra-c2012-12.2] ; DEV-09 */
    httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
    cfg.max_open_sockets = (uint16_t)n_sock;
    cfg.lru_purge_enable = true;
    cfg.close_fn = on_close;
    cfg.uri_match_fn = httpd_uri_match_wildcard;
    cfg.stack_size = 8192U;
    if (httpd_start(&s_srv, &cfg) != ESP_OK) {
        aq_log_error("web", "httpd_start loi");
    } else {
        register_uri("/", HTTP_GET, h_index, false);
        register_uri("/app.js", HTTP_GET, h_app, false);
        register_uri("/vendor/chart.umd.min.js", HTTP_GET, h_chart, false);
        register_uri("/ws", HTTP_GET, ws_handler, true);
        register_uri("/api/*", HTTP_GET, h_api_get, false);
        register_uri("/api/*", HTTP_POST, h_api_post, false);
        (void)aq_bus_add_sink(AQBUS_SRC_WS, to_ws, NULL);
        aq_log_info("web", "dashboard: http://airguard.local/");
    }
}
