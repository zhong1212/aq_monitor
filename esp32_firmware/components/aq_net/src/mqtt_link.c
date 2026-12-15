/*
 * mqtt_link.c - esp-mqtt <-> aq_bus
 *
 *  bus -> broker : sink AQBUS_SRC_MQTT, esp_mqtt_client_enqueue(store=true)
 *                  -> khong block; QoS1 nam trong outbox khi mat ket noi.
 *  broker -> bus : MQTT_EVENT_DATA -> aq_bus_publish(AQBUS_SRC_MQTT, ...)
 *                  (chi 2 topic dieu khien: profile, ota/cmd).
 *  Vong lap profile web -> broker -> web bi chan o aq_bus_core (AQBUS_UNCHANGED).
 *  Last Will: aq/sys/airguard-e9 = {"status":"offline"}, retain, QoS 1.
 */
#include "mqtt_link.h"
#include <string.h>
#include "aq_bus.h"
#include "aq_topics.h"
#include "aq_validate.h"
#include "esp_log.h"
#include "mqtt_client.h"
#include "sdkconfig.h"

static const char *TAG = "mqtt_link";
static esp_mqtt_client_handle_t s_cli = NULL;
static volatile bool s_up = false;

static const char ONLINE[]  = "{\"status\":\"online\"}";
static const char OFFLINE[] = "{\"status\":\"offline\"}";

bool mqtt_link_connected(void)
{
    return s_up;
}

/* Sink cua bus: goi khi dang giu khoa bus -> chi enqueue, khong cho mang. */
static void to_broker(void *ctx, const char *topic, const char *payload,
                      size_t len, uint8_t qos, bool retain)
{
    (void)ctx;
    if (s_cli != NULL) {
        /* store=true: ban tin vao outbox ngay ca khi dang mat ket noi (QoS>0).
         * QoS 0 (aq/sensor/raw) khi offline bi bo - mau sau se thay the. */
        if ((qos > 0U) || s_up) {
            (void)esp_mqtt_client_enqueue(s_cli, topic, payload, (int)len, qos, retain ? 1 : 0, true);
        }
    }
}

static void on_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    esp_mqtt_event_handle_t ev = data;
    (void)arg;
    (void)base;
    switch ((esp_mqtt_event_id_t)id) {
    case MQTT_EVENT_CONNECTED:
        s_up = true;
        ESP_LOGI(TAG, "connected");
        (void)esp_mqtt_client_subscribe(s_cli, AQ_TOPIC_PROFILE, AQ_QOS_PROFILE);
        (void)esp_mqtt_client_subscribe(s_cli, AQ_TOPIC_OTA_CMD, AQ_QOS_OTA_CMD);
        (void)esp_mqtt_client_publish(s_cli, AQ_TOPIC_SYS_DEVICE, ONLINE, 0, AQ_QOS_SYS, AQ_RETAIN_SYS);
        break;
    case MQTT_EVENT_DISCONNECTED:
        s_up = false;      /* esp-mqtt tu ket noi lai sau reconnect_timeout_ms */
        ESP_LOGW(TAG, "disconnected");
        break;
    case MQTT_EVENT_DATA: {
        /* Chi nhan ban tin tron 1 goi (current_data_offset == 0, du do dai). */
        char topic[AQV_TOPIC_MAX];
        if ((ev->current_data_offset == 0) && (ev->data_len == ev->total_data_len)
            && (ev->topic_len > 0) && (ev->topic_len < (int)sizeof(topic))) {
            memcpy(topic, ev->topic, (size_t)ev->topic_len);
            topic[ev->topic_len] = '\0';
            if ((strcmp(topic, AQ_TOPIC_PROFILE) == 0) || (strcmp(topic, AQ_TOPIC_OTA_CMD) == 0)) {
                aqbus_rc_t rc = aq_bus_publish(AQBUS_SRC_MQTT, topic, ev->data, (size_t)ev->data_len,
                                               (uint8_t)ev->qos, ev->retain);
                ESP_LOGD(TAG, "rx %s rc=%d", topic, (int)rc);
            }
        }
        break;
    }
    default:
        break;
    }
}

void mqtt_link_start(void)
{
    if (strlen(CONFIG_AQ_MQTT_URI) == 0U) {
        ESP_LOGI(TAG, "khong cau hinh broker -> chi chay web noi bo");
        return;
    }
    const esp_mqtt_client_config_t cfg = {
        .broker.address.uri = CONFIG_AQ_MQTT_URI,
        .credentials.username = CONFIG_AQ_MQTT_USER,
        .credentials.client_id = "airguard-e9",
        .credentials.authentication.password = CONFIG_AQ_MQTT_PASS,
        .session.keepalive = AQ_MQTT_KEEPALIVE_S,
        .session.last_will = {
            .topic = AQ_TOPIC_SYS_DEVICE,
            .msg = OFFLINE,
            .msg_len = (int)(sizeof(OFFLINE) - 1U),
            .qos = AQ_QOS_SYS,
            .retain = AQ_RETAIN_SYS,
        },
        .network.reconnect_timeout_ms = 5000,
        .outbox.limit = 16 * 1024,      /* tran bo nho khi mat broker lau */
    };
    s_cli = esp_mqtt_client_init(&cfg);
    (void)esp_mqtt_client_register_event(s_cli, ESP_EVENT_ANY_ID, on_event, NULL);
    (void)aq_bus_add_sink(AQBUS_SRC_MQTT, to_broker, NULL);
    (void)esp_mqtt_client_start(s_cli);
}
