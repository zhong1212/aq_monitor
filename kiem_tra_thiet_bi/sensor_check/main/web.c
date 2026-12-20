#include "web.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "esp_http_server.h"
#include "lwip/sockets.h"
#include "net.h"
#include "store.h"

extern const uint8_t app_html_start[] asm("_binary_app_lcd_html_start");
extern const uint8_t app_html_end[] asm("_binary_app_lcd_html_end");
extern const uint8_t wifi_html_start[] asm("_binary_wifi_html_start");
extern const uint8_t wifi_html_end[] asm("_binary_wifi_html_end");
extern const uint8_t chart_gz_start[] asm("_binary_chart_umd_min_js_gz_start");
extern const uint8_t chart_gz_end[] asm("_binary_chart_umd_min_js_gz_end");

static void emit_chunk(void *ctx, const char *s, size_t n)
{
    httpd_resp_send_chunk((httpd_req_t *)ctx, s, (ssize_t)n);
}

static void json_head(httpd_req_t *r)
{
    httpd_resp_set_type(r, "application/json; charset=utf-8");
    httpd_resp_set_hdr(r, "Cache-Control", "no-store");
}

static int query_int(httpd_req_t *r, const char *key, int def)
{
    char q[96];
    char v[16];
    if (httpd_req_get_url_query_str(r, q, sizeof q) != ESP_OK || httpd_query_key_value(q, key, v, sizeof v) != ESP_OK) {
        return def;
    }
    return atoi(v);
}

static bool from_ap(httpd_req_t *r)
{
    struct sockaddr_in6 a;
    socklen_t l = sizeof a;
    int fd = httpd_req_to_sockfd(r);
    if (getsockname(fd, (struct sockaddr *)&a, &l) != 0) {
        return false;
    }
    uint32_t ip = 0;
    if (a.sin6_family == AF_INET) {
        ip = ((struct sockaddr_in *)&a)->sin_addr.s_addr;
    } else {
        ip = a.sin6_addr.un.u32_addr[3];
    }
    return ip == htonl(0xC0A80401);
}

static esp_err_t send_page(httpd_req_t *r, const uint8_t *s, const uint8_t *e)
{
    httpd_resp_set_type(r, "text/html; charset=utf-8");
    httpd_resp_set_hdr(r, "Cache-Control", "no-cache");
    return httpd_resp_send(r, (const char *)s, e - s);
}

static esp_err_t h_root(httpd_req_t *r)
{
    return send_page(r, app_html_start, app_html_end);
}

static esp_err_t h_wifi_page(httpd_req_t *r)
{
    return send_page(r, wifi_html_start, wifi_html_end);
}

static esp_err_t h_chart(httpd_req_t *r)
{
    httpd_resp_set_type(r, "application/javascript");
    httpd_resp_set_hdr(r, "Content-Encoding", "gzip");
    httpd_resp_set_hdr(r, "Cache-Control", "max-age=604800");
    return httpd_resp_send(r, (const char *)chart_gz_start, chart_gz_end - chart_gz_start);
}

static esp_err_t h_latest(httpd_req_t *r)
{
    char net[320];
    net_json(net, sizeof net);
    json_head(r);
    store_json_latest(emit_chunk, r, net);
    return httpd_resp_send_chunk(r, NULL, 0);
}

static esp_err_t h_history(httpd_req_t *r)
{
    char q[96];
    char metric[8] = "";
    if (httpd_req_get_url_query_str(r, q, sizeof q) == ESP_OK) {
        httpd_query_key_value(q, "metric", metric, sizeof metric);
    }
    json_head(r);
    int hours = query_int(r, "hours", 24);
    if (hours < 1 || hours > 168) {
        httpd_resp_set_status(r, "400 Bad Request");
        return httpd_resp_sendstr(r, "{\"error\":\"hours phai 1..168\"}");
    }
    if (!store_json_history(emit_chunk, r, metric, hours)) {
        httpd_resp_set_status(r, "400 Bad Request");
        return httpd_resp_sendstr(r, "{\"error\":\"metric khong hop le\"}");
    }
    return httpd_resp_send_chunk(r, NULL, 0);
}

static esp_err_t h_fc_hist(httpd_req_t *r)
{
    json_head(r);
    store_json_forecast_history(emit_chunk, r, query_int(r, "hours", 24));
    return httpd_resp_send_chunk(r, NULL, 0);
}

static esp_err_t h_ai_hist(httpd_req_t *r)
{
    json_head(r);
    store_json_ai_history(emit_chunk, r, query_int(r, "hours", 24));
    return httpd_resp_send_chunk(r, NULL, 0);
}

static esp_err_t h_settime(httpd_req_t *r)
{
    char q[48];
    char v[24];
    json_head(r);
    if (!store_time_ok() && httpd_req_get_url_query_str(r, q, sizeof q) == ESP_OK && httpd_query_key_value(q, "t", v, sizeof v) == ESP_OK) {
        double t = atof(v);
        if (t > 1704067200.0) {
            store_set_time(t);
            printf("INFO,Da lay gio tu dien thoai\n");
        }
    }
    return httpd_resp_sendstr(r, store_time_ok() ? "{\"ok\":true}" : "{\"ok\":false}");
}

static esp_err_t h_wifi_get(httpd_req_t *r)
{
    char b[320];
    net_json(b, sizeof b);
    json_head(r);
    return httpd_resp_sendstr(r, b);
}

static void url_decode(char *s)
{
    char *o = s;
    for (; *s != '\0'; s++) {
        if (*s == '+') {
            *o++ = ' ';
        } else if (*s == '%' && s[1] != '\0' && s[2] != '\0') {
            char h[3] = { s[1], s[2], '\0' };
            *o++ = (char)strtol(h, NULL, 16);
            s += 2;
        } else {
            *o++ = *s;
        }
    }
    *o = '\0';
}

static esp_err_t h_wifi_post(httpd_req_t *r)
{
    char body[300];
    char ssid[100] = "";
    char pass[200] = "";
    int n = 0;
    json_head(r);
    if (r->content_len >= sizeof body) {
        httpd_resp_set_status(r, "400 Bad Request");
        return httpd_resp_sendstr(r, "{\"ok\":false}");
    }
    while (n < (int)r->content_len) {
        int k = httpd_req_recv(r, body + n, r->content_len - (size_t)n);
        if (k <= 0) {
            return ESP_FAIL;
        }
        n += k;
    }
    body[n] = '\0';
    httpd_query_key_value(body, "ssid", ssid, sizeof ssid);
    httpd_query_key_value(body, "pass", pass, sizeof pass);
    url_decode(ssid);
    url_decode(pass);
    if (!net_save(ssid, pass)) {
        httpd_resp_set_status(r, "400 Bad Request");
        return httpd_resp_sendstr(r, "{\"ok\":false}");
    }
    return httpd_resp_sendstr(r, "{\"ok\":true}");
}

static esp_err_t h_wifi_forget(httpd_req_t *r)
{
    net_forget();
    json_head(r);
    return httpd_resp_sendstr(r, "{\"ok\":true}");
}

static esp_err_t h_wifi_scan(httpd_req_t *r)
{
    char *b = malloc(2048);
    if (b == NULL) {
        return httpd_resp_send_500(r);
    }
    net_scan_json(b, 2048);
    json_head(r);
    esp_err_t e = httpd_resp_sendstr(r, b);
    free(b);
    return e;
}

static esp_err_t h_404(httpd_req_t *r, httpd_err_code_t code)
{
    (void)code;
    if (strncmp(r->uri, "/api/", 5) == 0) {
        json_head(r);
        httpd_resp_set_status(r, "404 Not Found");
        return httpd_resp_sendstr(r, "{\"error\":\"khong co\"}");
    }
    httpd_resp_set_status(r, "302 Found");
    if (from_ap(r)) {
        httpd_resp_set_hdr(r, "Location", net_sta_configured() ? "http://" NET_AP_IP "/" : "http://" NET_AP_IP "/wifi");
    } else {
        httpd_resp_set_hdr(r, "Location", "/");
    }
    return httpd_resp_send(r, NULL, 0);
}

void web_start(void)
{
    httpd_handle_t s = NULL;
    httpd_config_t c = HTTPD_DEFAULT_CONFIG();
    c.max_uri_handlers = 20;
    c.stack_size = 8192;
    c.max_open_sockets = 7;
    c.lru_purge_enable = true;
    if (httpd_start(&s, &c) != ESP_OK) {
        printf("INFO,Khong mo duoc web server\n");
        return;
    }
    const httpd_uri_t uris[] = {
        { .uri = "/", .method = HTTP_GET, .handler = h_root },
        { .uri = "/index.html", .method = HTTP_GET, .handler = h_root },
        { .uri = "/wifi", .method = HTTP_GET, .handler = h_wifi_page },
        { .uri = "/chart.umd.min.js", .method = HTTP_GET, .handler = h_chart },
        { .uri = "/api/latest", .method = HTTP_GET, .handler = h_latest },
        { .uri = "/api/history", .method = HTTP_GET, .handler = h_history },
        { .uri = "/api/forecast_history", .method = HTTP_GET, .handler = h_fc_hist },
        { .uri = "/api/ai_history", .method = HTTP_GET, .handler = h_ai_hist },
        { .uri = "/api/settime", .method = HTTP_POST, .handler = h_settime },
        { .uri = "/api/wifi", .method = HTTP_GET, .handler = h_wifi_get },
        { .uri = "/api/wifi", .method = HTTP_POST, .handler = h_wifi_post },
        { .uri = "/api/wifi/forget", .method = HTTP_POST, .handler = h_wifi_forget },
        { .uri = "/api/wifi/scan", .method = HTTP_GET, .handler = h_wifi_scan },
    };
    for (size_t i = 0; i < sizeof uris / sizeof uris[0]; i++) {
        httpd_register_uri_handler(s, &uris[i]);
    }
    httpd_register_err_handler(s, HTTPD_404_NOT_FOUND, h_404);
}
