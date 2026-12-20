#include "net.h"

#include <stdio.h>
#include <string.h>

#include "esp_event.h"
#include "esp_netif.h"
#include "esp_netif_sntp.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "lwip/sockets.h"
#include "nvs.h"

#define NVS_NS "wifi"

static esp_netif_t *s_sta_netif;
static char s_ssid[33];
static char s_pass[65];
static volatile bool s_connected;
static volatile int s_fails;
static char s_ip[16];
static bool s_sntp_started;
static esp_timer_handle_t s_retry;
static volatile int s_reason;

static void json_str(char *out, size_t n, const char *s)
{
    size_t k = 0;
    for (; *s != '\0' && k + 7 < n; s++) {
        unsigned char c = (unsigned char)*s;
        if (c == '"' || c == '\\') {
            out[k++] = '\\';
            out[k++] = (char)c;
        } else if (c < 0x20) {
            k += (size_t)snprintf(out + k, n - k, "\\u%04x", c);
        } else {
            out[k++] = (char)c;
        }
    }
    out[k] = '\0';
}

static void load_creds(void)
{
    nvs_handle_t h;
    size_t a = sizeof s_ssid;
    size_t b = sizeof s_pass;
    s_ssid[0] = '\0';
    s_pass[0] = '\0';
    if (nvs_open(NVS_NS, NVS_READONLY, &h) != ESP_OK) {
        return;
    }
    if (nvs_get_str(h, "ssid", s_ssid, &a) != ESP_OK) {
        s_ssid[0] = '\0';
    }
    if (nvs_get_str(h, "pass", s_pass, &b) != ESP_OK) {
        s_pass[0] = '\0';
    }
    nvs_close(h);
}

static void apply_sta(void)
{
    wifi_config_t c = { 0 };
    strncpy((char *)c.sta.ssid, s_ssid, sizeof c.sta.ssid);
    strncpy((char *)c.sta.password, s_pass, sizeof c.sta.password);
    c.sta.threshold.authmode = s_pass[0] ? WIFI_AUTH_WEP : WIFI_AUTH_OPEN;
    c.sta.scan_method = WIFI_ALL_CHANNEL_SCAN;
    esp_wifi_set_config(WIFI_IF_STA, &c);
}

static void retry_cb(void *arg)
{
    (void)arg;
    if (s_ssid[0] != '\0' && !s_connected) {
        esp_wifi_connect();
    }
}

static void start_sntp(void)
{
    if (s_sntp_started) {
        return;
    }
    esp_sntp_config_t cfg = ESP_NETIF_SNTP_DEFAULT_CONFIG_MULTIPLE(2, ESP_SNTP_SERVER_LIST("pool.ntp.org", "time.google.com"));
    if (esp_netif_sntp_init(&cfg) == ESP_OK) {
        s_sntp_started = true;
    }
}

static void on_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    (void)arg;
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) {
        if (s_ssid[0] != '\0') {
            esp_wifi_connect();
        }
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        wifi_event_sta_disconnected_t *d = data;
        bool was = s_connected;
        s_connected = false;
        s_ip[0] = '\0';
        s_reason = d ? d->reason : 0;
        s_fails++;
        if (was) {
            printf("INFO,Mat ket noi Wi-Fi %s, dang thu lai\n", s_ssid);
        }
        if (s_ssid[0] != '\0') {
            esp_timer_stop(s_retry);
            esp_timer_start_once(s_retry, s_fails < 5 ? 5000000ULL : 30000000ULL);
        }
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        ip_event_got_ip_t *e = data;
        snprintf(s_ip, sizeof s_ip, IPSTR, IP2STR(&e->ip_info.ip));
        s_connected = true;
        s_fails = 0;
        printf("INFO,Da vao Wi-Fi %s, mo app tai http://%s\n", s_ssid, s_ip);
        start_sntp();
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_AP_STACONNECTED) {
        printf("INFO,Co thiet bi vao Wi-Fi %s, mo http://%s\n", NET_AP_SSID, NET_AP_IP);
    }
}

static void dns_task(void *arg)
{
    uint8_t q[512];
    (void)arg;
    int sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    struct sockaddr_in a = { .sin_family = AF_INET, .sin_port = htons(53), .sin_addr.s_addr = htonl(INADDR_ANY) };
    if (sock < 0 || bind(sock, (struct sockaddr *)&a, sizeof a) < 0) {
        printf("INFO,Khong mo duoc DNS cho trang cai dat\n");
        vTaskDelete(NULL);
        return;
    }
    for (;;) {
        struct sockaddr_in from;
        socklen_t fl = sizeof from;
        int n = recvfrom(sock, q, sizeof q - 16, 0, (struct sockaddr *)&from, &fl);
        if (n < 12 || (q[2] & 0x80) != 0) {
            continue;
        }
        int p = 12;
        while (p < n && q[p] != 0) {
            p += q[p] + 1;
        }
        p += 5;
        if (p > n) {
            continue;
        }
        uint16_t qtype = (uint16_t)((q[p - 4] << 8) | q[p - 3]);
        q[2] = 0x81;
        q[3] = 0x80;
        q[4] = 0;
        q[5] = 1;
        q[6] = 0;
        q[7] = qtype == 1 ? 1 : 0;
        q[8] = q[9] = q[10] = q[11] = 0;
        int len = p;
        if (qtype == 1) {
            static const uint8_t ans[16] = { 0xC0, 0x0C, 0, 1, 0, 1, 0, 0, 0, 30, 0, 4, 192, 168, 4, 1 };
            memcpy(q + len, ans, sizeof ans);
            len += (int)sizeof ans;
        }
        sendto(sock, q, (size_t)len, 0, (struct sockaddr *)&from, fl);
    }
}

void net_init(void)
{
    wifi_init_config_t ic = WIFI_INIT_CONFIG_DEFAULT();
    wifi_config_t ap = { 0 };
    esp_timer_create_args_t ta = { .callback = retry_cb, .name = "wifi_retry" };
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_create_default_wifi_ap();
    s_sta_netif = esp_netif_create_default_wifi_sta();
    esp_netif_set_hostname(s_sta_netif, "airguard-e9");
    ESP_ERROR_CHECK(esp_wifi_init(&ic));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, on_event, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, on_event, NULL));
    ESP_ERROR_CHECK(esp_timer_create(&ta, &s_retry));
    strcpy((char *)ap.ap.ssid, NET_AP_SSID);
    ap.ap.ssid_len = (uint8_t)strlen(NET_AP_SSID);
    strcpy((char *)ap.ap.password, NET_AP_PASS);
    ap.ap.authmode = WIFI_AUTH_WPA2_PSK;
    ap.ap.max_connection = 4;
    ap.ap.channel = 1;
    load_creds();
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_APSTA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_AP, &ap));
    apply_sta();
    ESP_ERROR_CHECK(esp_wifi_start());
    esp_wifi_set_ps(WIFI_PS_NONE);
    xTaskCreate(dns_task, "dns", 3072, NULL, 3, NULL);
    if (s_ssid[0] != '\0') {
        printf("INFO,Dang vao Wi-Fi da luu: %s\n", s_ssid);
    } else {
        printf("INFO,Chua cai Wi-Fi. Dien thoai vao Wi-Fi %s (mat khau %s) roi mo http://%s/wifi\n", NET_AP_SSID, NET_AP_PASS, NET_AP_IP);
    }
}

bool net_save(const char *ssid, const char *pass)
{
    nvs_handle_t h;
    if (ssid == NULL || ssid[0] == '\0' || strlen(ssid) > 32 || strlen(pass) > 64) {
        return false;
    }
    if (nvs_open(NVS_NS, NVS_READWRITE, &h) != ESP_OK) {
        return false;
    }
    bool ok = nvs_set_str(h, "ssid", ssid) == ESP_OK && nvs_set_str(h, "pass", pass) == ESP_OK && nvs_commit(h) == ESP_OK;
    nvs_close(h);
    if (!ok) {
        return false;
    }
    strncpy(s_ssid, ssid, sizeof s_ssid - 1);
    strncpy(s_pass, pass, sizeof s_pass - 1);
    s_fails = 0;
    s_reason = 0;
    esp_timer_stop(s_retry);
    esp_wifi_disconnect();
    apply_sta();
    esp_wifi_connect();
    printf("INFO,Da luu Wi-Fi %s, dang ket noi\n", s_ssid);
    return true;
}

void net_forget(void)
{
    nvs_handle_t h;
    if (nvs_open(NVS_NS, NVS_READWRITE, &h) == ESP_OK) {
        nvs_erase_all(h);
        nvs_commit(h);
        nvs_close(h);
    }
    s_ssid[0] = '\0';
    s_pass[0] = '\0';
    if (s_retry != NULL) {
        esp_timer_stop(s_retry);
        esp_wifi_disconnect();
        apply_sta();
    }
    printf("INFO,Da xoa Wi-Fi da luu\n");
}

bool net_sta_connected(void)
{
    return s_connected;
}

bool net_sta_configured(void)
{
    return s_ssid[0] != '\0';
}

void net_sta_ip(char *buf, size_t n)
{
    snprintf(buf, n, "%s", s_ip);
}

void net_lcd_text(int phase, char *buf, size_t n)
{
    if (s_connected) {
        snprintf(buf, n, "%s", s_ip);
    } else if (phase % 2 == 0) {
        snprintf(buf, n, "WiFi %s", NET_AP_SSID);
    } else {
        snprintf(buf, n, "%s", NET_AP_IP);
    }
}

int net_json(char *buf, size_t n)
{
    char ss[80];
    json_str(ss, sizeof ss, s_ssid);
    return snprintf(buf, n, "{\"ap_ssid\":\"%s\",\"ap_ip\":\"%s\",\"sta_ssid\":\"%s\",\"sta_configured\":%s,\"sta_connected\":%s,\"sta_ip\":\"%s\",\"fails\":%d,\"reason\":%d}",
                    NET_AP_SSID, NET_AP_IP, ss, s_ssid[0] ? "true" : "false", s_connected ? "true" : "false", s_ip, s_fails, s_reason);
}

int net_scan_json(char *buf, size_t n)
{
    wifi_scan_config_t sc = { .show_hidden = false };
    wifi_ap_record_t rec[16];
    uint16_t cnt = 16;
    int k = snprintf(buf, n, "{\"aps\":[");
    if (esp_wifi_scan_start(&sc, true) == ESP_OK && esp_wifi_scan_get_ap_records(&cnt, rec) == ESP_OK) {
        bool first = true;
        for (int i = 0; i < cnt && k < (int)n - 120; i++) {
            char ss[80];
            if (rec[i].ssid[0] == '\0') {
                continue;
            }
            json_str(ss, sizeof ss, (const char *)rec[i].ssid);
            k += snprintf(buf + k, n - (size_t)k, "%s{\"ssid\":\"%s\",\"rssi\":%d,\"open\":%s}", first ? "" : ",", ss, rec[i].rssi,
                          rec[i].authmode == WIFI_AUTH_OPEN ? "true" : "false");
            first = false;
        }
    }
    k += snprintf(buf + k, n - (size_t)k, "]}");
    return k;
}
