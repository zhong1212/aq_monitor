/*
 * mqtt_link.c - esp-mqtt <-> aq_bus (MISRA C:2012)
 *
 *  bus -> broker : sink AQBUS_SRC_MQTT, esp_mqtt_client_enqueue(store=true)
 *                  -> khong block; QoS1 nam trong outbox khi mat ket noi.
 *  broker -> bus : MQTT_EVENT_DATA -> aq_bus_publish(AQBUS_SRC_MQTT, ...)
 *                  (chi 2 topic dieu khien: profile, ota/cmd).
 *  Vong lap profile web -> broker -> web bi chan o aq_bus_core (AQBUS_UNCHANGED).
 *  Last Will: aq/sys/airguard-e9 = {"status":"offline"}, retain, QoS 1.
 */
#include "mqtt_link.h"
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include "aq_buf.h"
#include "aq_bus.h"
#include "aq_log.h"
#include "aq_topics.h"
#include "aq_validate.h"
#include "mqtt_client.h"
#include "sdkconfig.h"

static esp_mqtt_client_handle_t s_cli = NULL;
static volatile bool            s_mqtt_up = false;

bool mqtt_link_connected(void)
{
    return s_mqtt_up;
}

/* Sink cua bus: goi khi dang giu khoa bus -> chi enqueue, khong cho mang. */
static void to_broker(void *ctx, const char *topic, const char *payload,
                      size_t len, uint8_t qos, bool retain)
{
    (void)ctx;
    /* store=true: ban tin vao outbox ngay ca khi dang mat ket noi (QoS>0).
     * QoS 0 (aq/sensor/raw) khi offline bi bo - mau sau se thay the. */
    if ((s_cli != NULL) && ((qos > 0U) || s_mqtt_up)) {
        (void)esp_mqtt_client_enqueue(s_cli, topic, payload, (int)len, (int)qos, retain ? 1 : 0, true);
    }
}

/* Ban tin tu broker: chi nhan tron 1 goi va chi 2 topic dieu khien. */
static void on_data(const esp_mqtt_event_t *ev)
{
    char topic[AQV_TOPIC_MAX];
    const bool whole = (ev->current_data_offset == 0) && (ev->data_len == ev->total_data_len);
    const bool fits  = (ev->topic_len > 0) && ((size_t)ev->topic_len < sizeof(topic));

    if (whole && fits) {
        (void)memcpy(topic, ev->topic, (size_t)ev->topic_len);
        topic[ev->topic_len] = '\0';
        if (aq_streq(topic, AQ_TOPIC_PROFILE) || aq_streq(topic, AQ_TOPIC_OTA_CMD)) {
            (void)aq_bus_publish(AQBUS_SRC_MQTT, topic, ev->data, (size_t)ev->data_len,
                                 (uint8_t)ev->qos, ev->retain);
            aq_log_debug("mqtt_link", topic);
        }
    }
}

/* Chu ky ham do esp_event quy dinh (data khong the khai bao const). */
/* cppcheck-suppress constParameterCallback */
static void on_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    static const char ONLINE[] = "{\"status\":\"online\"}";
    /* cppcheck-suppress misra-c2012-11.5 ; DEV-07: du lieu su kien la void* theo API esp_event */
    const esp_mqtt_event_t *ev = (const esp_mqtt_event_t *)data;
    (void)arg;
    (void)base;

    if (id == (int32_t)MQTT_EVENT_CONNECTED) {
        s_mqtt_up = true;
        aq_log_info("mqtt_link", "connected");
        (void)esp_mqtt_client_subscribe_single(s_cli, AQ_TOPIC_PROFILE, AQ_QOS_PROFILE);
        (void)esp_mqtt_client_subscribe_single(s_cli, AQ_TOPIC_OTA_CMD, AQ_QOS_OTA_CMD);
        (void)esp_mqtt_client_publish(s_cli, AQ_TOPIC_SYS_DEVICE, ONLINE, 0, AQ_QOS_SYS, AQ_RETAIN_SYS);
    } else if (id == (int32_t)MQTT_EVENT_DISCONNECTED) {
        s_mqtt_up = false;      /* esp-mqtt tu ket noi lai sau reconnect_timeout_ms */
        aq_log_warn("mqtt_link", "disconnected");
    } else if (id == (int32_t)MQTT_EVENT_DATA) {
        on_data(ev);
    } else {
        /* su kien khac: bo qua */
    }
}

void mqtt_link_start(void)
{
    static const char OFFLINE[] = "{\"status\":\"offline\"}";

    if (aq_strnlen(CONFIG_AQ_MQTT_URI, 1U) == 0U) {
        aq_log_info("mqtt_link", "khong cau hinh broker -> chi chay web noi bo");
    } else {
        esp_mqtt_client_config_t cfg;
        (void)memset(&cfg, 0, sizeof(cfg));
        cfg.broker.address.uri = CONFIG_AQ_MQTT_URI;
        cfg.credentials.username = CONFIG_AQ_MQTT_USER;
        cfg.credentials.client_id = "airguard-e9";
        cfg.credentials.authentication.password = CONFIG_AQ_MQTT_PASS;
        cfg.session.keepalive = AQ_MQTT_KEEPALIVE_S;
        cfg.session.last_will.topic = AQ_TOPIC_SYS_DEVICE;
        cfg.session.last_will.msg = OFFLINE;
        cfg.session.last_will.msg_len = 0;          /* 0 -> esp-mqtt tu tinh do dai chuoi */
        cfg.session.last_will.qos = AQ_QOS_SYS;
        cfg.session.last_will.retain = AQ_RETAIN_SYS;
        cfg.network.reconnect_timeout_ms = 5000;
        cfg.outbox.limit = 16384U;                   /* tran bo nho khi mat broker lau */

        s_cli = esp_mqtt_client_init(&cfg);
        if (s_cli == NULL) {
            aq_log_error("mqtt_link", "esp_mqtt_client_init loi");
        } else {
            (void)esp_mqtt_client_register_event(s_cli, MQTT_EVENT_ANY, on_event, NULL);
            (void)aq_bus_add_sink(AQBUS_SRC_MQTT, to_broker, NULL);
            (void)esp_mqtt_client_start(s_cli);
        }
    }
}
