/*
 * sim.c - Demo tren laptop: chay CHUNG phan loi aq_core cua firmware ESP32
 * (aq_bus_core, aq_api, aq_wsmsg, hist_ring) + giao dien web nhung trong flash.
 * Thay lop ESP-IDF bang POSIX: socket + poll() (1 luong), libmosquitto (tuy chon).
 * KHONG phai firmware: dung de demo va kiem thu tich hop khi chua co board.
 *
 *  ./aq_sim [-p 8080] [-s nau_an|dong_nguoi|binh_thuong] [-t 1000] [-m 127.0.0.1:1883] [-r web_dir]
 */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <mosquitto.h>
#include <netinet/in.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include "aq_api.h"
#include "aq_bus_core.h"
#include "aq_topics.h"
#include "aq_wsmsg.h"
#include "fake_sensor.h"

#define MAXC 32
typedef struct { int fd; int ws; char in[4096]; size_t n; } cli_t;

static aqbus_core_t bus;
static aq_hist_t    hist;
static aq_events_t  events;
static aq_api_t     api;
static cli_t        cli[MAXC];
static struct mosquitto *mq = NULL;
static int          mq_up = 0;
static const char  *webdir = "../components/aq_net/web";
static time_t       t0;
static volatile sig_atomic_t stop_flag = 0;
static uint32_t     ws_dropped = 0;

static uint32_t now_s(void) { return (uint32_t)time(NULL); }

/* ---------- SHA-1 + base64 cho bat tay WebSocket (RFC 6455) ---------- */
static uint32_t rol(uint32_t x, int n) { return (x << n) | (x >> (32 - n)); }
static void sha1(const uint8_t *msg, size_t len, uint8_t out[20])
{
    uint32_t h[5] = { 0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476, 0xC3D2E1F0 };
    uint8_t blk[64];
    size_t total = ((len + 8) / 64 + 1) * 64;
    for (size_t off = 0; off < total; off += 64) {
        for (size_t i = 0; i < 64; i++) {
            size_t p = off + i;
            uint8_t b = 0;
            if (p < len) b = msg[p];
            else if (p == len) b = 0x80;
            else if (p >= total - 8) b = (uint8_t)(((uint64_t)len * 8) >> (8 * (total - 1 - p)));
            blk[i] = b;
        }
        uint32_t w[80];
        for (int i = 0; i < 16; i++) w[i] = (uint32_t)blk[4*i] << 24 | (uint32_t)blk[4*i+1] << 16 | (uint32_t)blk[4*i+2] << 8 | blk[4*i+3];
        for (int i = 16; i < 80; i++) w[i] = rol(w[i-3] ^ w[i-8] ^ w[i-14] ^ w[i-16], 1);
        uint32_t a = h[0], b = h[1], c = h[2], d = h[3], e = h[4];
        for (int i = 0; i < 80; i++) {
            uint32_t f, k;
            if (i < 20) { f = (b & c) | (~b & d); k = 0x5A827999; }
            else if (i < 40) { f = b ^ c ^ d; k = 0x6ED9EBA1; }
            else if (i < 60) { f = (b & c) | (b & d) | (c & d); k = 0x8F1BBCDC; }
            else { f = b ^ c ^ d; k = 0xCA62C1D6; }
            uint32_t t = rol(a, 5) + f + e + k + w[i];
            e = d; d = c; c = rol(b, 30); b = a; a = t;
        }
        h[0] += a; h[1] += b; h[2] += c; h[3] += d; h[4] += e;
    }
    for (int i = 0; i < 5; i++) { out[4*i] = h[i] >> 24; out[4*i+1] = h[i] >> 16; out[4*i+2] = h[i] >> 8; out[4*i+3] = h[i]; }
}
static void b64(const uint8_t *in, size_t n, char *out)
{
    static const char T[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    size_t o = 0;
    for (size_t i = 0; i < n; i += 3) {
        uint32_t v = (uint32_t)in[i] << 16 | (i + 1 < n ? (uint32_t)in[i+1] << 8 : 0) | (i + 2 < n ? in[i+2] : 0);
        out[o++] = T[v >> 18 & 63]; out[o++] = T[v >> 12 & 63];
        out[o++] = i + 1 < n ? T[v >> 6 & 63] : '=';
        out[o++] = i + 2 < n ? T[v & 63] : '=';
    }
    out[o] = 0;
}

/* ---------- gui ---------- */
static void send_all(int fd, const char *p, size_t n)
{
    while (n > 0) {
        ssize_t r = send(fd, p, n, MSG_NOSIGNAL);
        if (r <= 0) { if (r < 0 && errno == EINTR) continue; return; }
        p += r; n -= (size_t)r;
    }
}
static void ws_send(int fd, const char *p, size_t n)
{
    uint8_t h[10]; size_t hl;
    h[0] = 0x81;
    if (n < 126) { h[1] = (uint8_t)n; hl = 2; }
    else { h[1] = 126; h[2] = (uint8_t)(n >> 8); h[3] = (uint8_t)n; hl = 4; }
    send_all(fd, (const char *)h, hl);
    send_all(fd, p, n);
}
static void close_cli(cli_t *c) { if (c->fd >= 0) close(c->fd); c->fd = -1; c->ws = 0; c->n = 0; }
static uint32_t ws_count(void) { uint32_t k = 0; for (int i = 0; i < MAXC; i++) if (cli[i].fd >= 0 && cli[i].ws) k++; return k; }

/* ---------- sink cua bus ---------- */
static void to_ws(void *ctx, const char *topic, const char *payload, size_t len, uint8_t qos, bool retain)
{
    (void)ctx; (void)qos; (void)retain;
    char mem[AQBUS_MAX_PAYLOAD + 96]; aq_buf_t b;
    aq_buf_init(&b, mem, sizeof mem);
    aqw_frame(&b, topic, payload, len);
    if (!aq_buf_ok(&b)) { ws_dropped++; return; }
    for (int i = 0; i < MAXC; i++) if (cli[i].fd >= 0 && cli[i].ws) ws_send(cli[i].fd, mem, b.len);
}
static void to_broker(void *ctx, const char *topic, const char *payload, size_t len, uint8_t qos, bool retain)
{
    (void)ctx;
    if (mq && (qos > 0 || mq_up)) mosquitto_publish(mq, NULL, topic, (int)len, payload, qos, retain);
    printf("  bus -> broker  %-18s %.60s\n", topic, payload);
}
static void on_connect(struct mosquitto *m, void *u, int rc)
{
    (void)u;
    if (rc != 0) return;
    mq_up = 1;
    mosquitto_subscribe(m, NULL, AQ_TOPIC_PROFILE, 1);
    mosquitto_subscribe(m, NULL, AQ_TOPIC_OTA_CMD, 1);
    mosquitto_publish(m, NULL, AQ_TOPIC_SYS_DEVICE, 19, "{\"status\":\"online\"}", 1, true);
    printf("== mqtt_link: ket noi broker\n");
}
static void on_disconnect(struct mosquitto *m, void *u, int rc) { (void)m; (void)u; (void)rc; mq_up = 0; printf("== mqtt_link: mat broker\n"); }
static void on_message(struct mosquitto *m, void *u, const struct mosquitto_message *msg)
{
    (void)m; (void)u;
    aqbus_rc_t rc = aqbus_core_publish(&bus, AQBUS_SRC_MQTT, msg->topic, msg->payload, (size_t)msg->payloadlen,
                                       (uint8_t)msg->qos, msg->retain);
    printf("  broker -> bus  %-18s rc=%s\n", msg->topic, rc == AQBUS_OK ? "OK" : rc == AQBUS_UNCHANGED ? "UNCHANGED (chan vong lap)" : "LOI");
}
static void fake_pub(const char *topic, const char *json, uint8_t qos, bool retain)
{
    (void)aqbus_core_publish(&bus, AQBUS_SRC_LOCAL, topic, json, strlen(json), qos, retain);
}

/* ---------- HTTP ---------- */
static void http_reply(int fd, int st, const char *type, const char *body, size_t n)
{
    char h[256];
    const char *msg = st == 200 ? "OK" : st == 400 ? "Bad Request" : st == 404 ? "Not Found" : "Internal Server Error";
    int hl = snprintf(h, sizeof h, "HTTP/1.1 %d %s\r\nContent-Type: %s\r\nContent-Length: %zu\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n", st, msg, type, n);
    send_all(fd, h, (size_t)hl);
    send_all(fd, body, n);
}
static void serve_file(int fd, const char *rel, const char *type)
{
    char path[512]; snprintf(path, sizeof path, "%s/%s", webdir, rel);
    FILE *f = fopen(path, "rb");
    if (!f) { http_reply(fd, 404, "text/plain", "404", 3); return; }
    fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
    char *buf = malloc((size_t)n);
    size_t got = fread(buf, 1, (size_t)n, f); fclose(f);
    http_reply(fd, 200, type, buf, got);
    free(buf);
}
static char *hdr(char *req, const char *name)
{
    char *p = strcasestr(req, name);
    if (!p) return NULL;
    p += strlen(name);
    while (*p == ' ') p++;
    return p;
}
static int handle_http(cli_t *c)
{
    c->in[c->n] = 0;
    char *end = strstr(c->in, "\r\n\r\n");
    if (!end) return 0;                         /* chua du header */
    char method[8], uri[256];
    if (sscanf(c->in, "%7s %255s", method, uri) != 2) return -1;
    size_t hlen = (size_t)(end + 4 - c->in);
    char *cl = hdr(c->in, "Content-Length:");
    size_t blen = cl ? (size_t)atoi(cl) : 0;
    if (c->n < hlen + blen) return 0;           /* chua du body */

    char path[256], query[256] = "";
    char *q = strchr(uri, '?');
    if (q) { *q = 0; snprintf(query, sizeof query, "%s", q + 1); }
    snprintf(path, sizeof path, "%s", uri);

    if (!strcmp(path, "/ws")) {
        char *key = hdr(c->in, "Sec-WebSocket-Key:");
        if (!key) return -1;
        char k[128]; size_t i = 0;
        while (key[i] && key[i] != '\r' && i < 60) { k[i] = key[i]; i++; }
        k[i] = 0;
        strcat(k, "258EAFA5-E914-47DA-95CA-C5AB0DC85B11");
        uint8_t d[20]; char acc[40];
        sha1((const uint8_t *)k, strlen(k), d); b64(d, 20, acc);
        char r[256];
        int n = snprintf(r, sizeof r, "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: %s\r\n\r\n", acc);
        send_all(c->fd, r, (size_t)n);
        c->ws = 1; c->n = 0;
        for (uint32_t s = 0; s < bus.n_slot; s++) {   /* snapshot nhu web_server.c */
            char mem[AQBUS_MAX_PAYLOAD + 96]; aq_buf_t b; aq_buf_init(&b, mem, sizeof mem);
            aqw_frame(&b, bus.slot[s].topic, bus.slot[s].payload, bus.slot[s].len);
            ws_send(c->fd, mem, b.len);
        }
        return 1;
    }
    if (!strncmp(path, "/api/", 5)) {
        static char out[64 * 1024]; aq_buf_t b; aq_buf_init(&b, out, sizeof out);
        api.uptime_s = (uint32_t)(time(NULL) - t0); api.broker_up = mq_up; api.ws_clients = ws_count(); api.ws_dropped = ws_dropped;
        uint32_t st = !strcmp(method, "POST") ? aq_api_post(&api, path, c->in + hlen, blen, &b)
                                               : aq_api_get(&api, path, query, &b);
        printf("  %s %s%s%s -> %u\n", method, path, *query ? "?" : "", query, st);
        http_reply(c->fd, (int)st, "application/json", out, b.len);
        return -1;
    }
    if (!strcmp(path, "/") || !strcmp(path, "/index.html")) serve_file(c->fd, "index.html", "text/html; charset=utf-8");
    else if (!strcmp(path, "/app.js")) serve_file(c->fd, "app.js", "application/javascript");
    else if (!strcmp(path, "/vendor/chart.umd.min.js")) serve_file(c->fd, "chart.umd.min.js", "application/javascript");
    else http_reply(c->fd, 404, "text/plain", "404", 3);
    return -1;
}
static int handle_ws(cli_t *c)
{
    /* Trinh duyet khong gui lenh; chi xu ly khung close (opcode 8). */
    if (c->n >= 2 && (c->in[0] & 0x0F) == 8) return -1;
    c->n = 0;
    return 1;
}

/* Lich su mau 3 gio truoc khi chay (de bieu do co du lieu) - DU LIEU GIA LAP:
 * nen PM2.5 ~10, mot lan nau an cach day ~90 phut (dinh ~85), CO2 tang dan. */
static void seed_history(void)
{
    uint32_t now = now_s();
    for (int i = 180; i >= 1; i--) {
        double pm = 10.0 + (i % 7) * 0.4;
        if (i <= 100 && i > 60) {                  /* 40 phut: tang nhanh roi giam dan */
            int k = 100 - i;
            pm += k < 8 ? k * 10.5 : 84.0 * (1.0 - (k - 8) / 32.0);
        }
        double co2 = 610 + (180 - i) * 1.6 + (i % 9) * 4;
        aq_minute_t m = { now - (uint32_t)i * 60U, (int16_t)(pm * 7), (int16_t)(pm * 10), (int16_t)(pm * 14),
                          (int16_t)(268 + (i % 5) + (i <= 100 && i > 60 ? 12 : 0)), (uint16_t)co2,
                          (uint16_t)(575 + (i % 4) * 5) };
        aqh_push(&hist, &m);
    }
}

static void on_sig(int s) { (void)s; stop_flag = 1; }

int main(int argc, char **argv)
{
    int port = 8080, tick = 1000, opt;
    const char *scen = "nau_an", *broker = NULL;
    while ((opt = getopt(argc, argv, "p:s:t:m:r:")) != -1) {
        if (opt == 'p') port = atoi(optarg);
        else if (opt == 's') scen = optarg;
        else if (opt == 't') tick = atoi(optarg);
        else if (opt == 'm') broker = optarg;
        else if (opt == 'r') webdir = optarg;
    }
    signal(SIGINT, on_sig); signal(SIGTERM, on_sig);
    setvbuf(stdout, NULL, _IOLBF, 0);          /* log tung dong (doc duoc khi kill -9) */
    setenv("TZ", "ICT-7", 1); tzset();
    t0 = time(NULL);
    for (int i = 0; i < MAXC; i++) cli[i].fd = -1;

    aqbus_core_init(&bus); aqh_init(&hist); aqe_init(&events);
    api = (aq_api_t){ &bus, &hist, &events, now_s, 0, false, 0, 0 };
    aqbus_core_add_sink(&bus, AQBUS_SRC_STORE, aq_api_sink, &api);
    aqbus_core_add_sink(&bus, AQBUS_SRC_WS, to_ws, NULL);
    seed_history();

    if (broker) {
        char host[128]; int bport = 1883;
        snprintf(host, sizeof host, "%s", broker);
        char *colon = strchr(host, ':'); if (colon) { *colon = 0; bport = atoi(colon + 1); }
        mosquitto_lib_init();
        mq = mosquitto_new("airguard-e9", true, NULL);
        mosquitto_will_set(mq, AQ_TOPIC_SYS_DEVICE, 20, "{\"status\":\"offline\"}", 1, true);
        mosquitto_connect_callback_set(mq, on_connect);
        mosquitto_disconnect_callback_set(mq, on_disconnect);
        mosquitto_message_callback_set(mq, on_message);
        mosquitto_reconnect_delay_set(mq, 1, 30, true);
        mosquitto_connect_async(mq, host, bport, AQ_MQTT_KEEPALIVE_S);
        aqbus_core_add_sink(&bus, AQBUS_SRC_MQTT, to_broker, NULL);
    }
    aqbus_core_publish(&bus, AQBUS_SRC_LOCAL, AQ_TOPIC_SYS_DEVICE, "{\"status\":\"online\"}", 19, 1, true);
    aqbus_core_publish(&bus, AQBUS_SRC_LOCAL, AQ_TOPIC_OTA_STATUS, "{\"version\":\"fw-0.3.0\",\"result\":\"ok\"}", 36, 1, true);

    int ls = socket(AF_INET, SOCK_STREAM, 0), one = 1;
    setsockopt(ls, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    struct sockaddr_in a = { .sin_family = AF_INET, .sin_port = htons((uint16_t)port), .sin_addr.s_addr = htonl(INADDR_ANY) };
    if (bind(ls, (struct sockaddr *)&a, sizeof a) < 0 || listen(ls, 16) < 0) { perror("bind"); return 1; }
    printf("== aq_sim (phan loi firmware ESP32 chay tren laptop) http://127.0.0.1:%d  kich ban=%s\n", port, scen);

    fake_state_t fs; fake_init(&fs, scen);
    struct timespec last; clock_gettime(CLOCK_MONOTONIC, &last);
    while (!stop_flag) {
        struct pollfd p[MAXC + 1]; int map[MAXC + 1], np = 0;
        p[np].fd = ls; p[np].events = POLLIN; map[np++] = -1;
        for (int i = 0; i < MAXC; i++) if (cli[i].fd >= 0) { p[np].fd = cli[i].fd; p[np].events = POLLIN; map[np++] = i; }
        poll(p, (nfds_t)np, 50);
        if (mq) {
            /* Tu goi mosquitto_loop -> phai tu ket noi lai (backoff 1 -> 30 s),
             * giong network.reconnect_timeout_ms cua esp-mqtt. */
            static time_t next_try = 0; static int backoff = 1;
            int rc = mosquitto_loop(mq, 0, 1);
            if (rc != MOSQ_ERR_SUCCESS && time(NULL) >= next_try) {
                if (mosquitto_reconnect(mq) == MOSQ_ERR_SUCCESS) backoff = 1;
                else backoff = backoff >= 16 ? 30 : backoff * 2;
                next_try = time(NULL) + backoff;
            }
        }
        for (int k = 0; k < np; k++) {
            if (!(p[k].revents & (POLLIN | POLLHUP | POLLERR))) continue;
            if (map[k] < 0) {
                int fd = accept(ls, NULL, NULL);
                if (fd < 0) continue;
                int slot = -1; for (int i = 0; i < MAXC; i++) if (cli[i].fd < 0) { slot = i; break; }
                if (slot < 0) { close(fd); continue; }
                cli[slot].fd = fd; cli[slot].ws = 0; cli[slot].n = 0;
                continue;
            }
            cli_t *c = &cli[map[k]];
            ssize_t r = recv(c->fd, c->in + c->n, sizeof c->in - 1 - c->n, 0);
            if (r <= 0) { close_cli(c); continue; }
            c->n += (size_t)r;
            int rc = c->ws ? handle_ws(c) : handle_http(c);
            if (rc < 0 || c->n >= sizeof c->in - 1) close_cli(c);
        }
        struct timespec now; clock_gettime(CLOCK_MONOTONIC, &now);
        long ms = (now.tv_sec - last.tv_sec) * 1000 + (now.tv_nsec - last.tv_nsec) / 1000000;
        if (ms >= tick) { last = now; fake_step(&fs, (uint32_t)time(NULL), 12U, fake_pub); }
    }
    if (mq) { mosquitto_disconnect(mq); mosquitto_destroy(mq); mosquitto_lib_cleanup(); }
    printf("\n== dung. bus pub=%u drop=%u dup=%u, lich su=%u diem\n", bus.n_pub, bus.n_drop, bus.n_dup, hist.count);
    return 0;
}
