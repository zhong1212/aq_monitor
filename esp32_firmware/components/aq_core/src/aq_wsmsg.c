/*
 * aq_wsmsg.c - Dong goi JSON cho WebSocket va /api/latest (MISRA C:2012)
 */
#include "aq_wsmsg.h"

static bool looks_json(const char *p, size_t len)
{
    bool ok = false;
    if (len > 0U) {
        char c = p[0];
        ok = (c == '{') || (c == '[') || (c == '-') || ((c >= '0') && (c <= '9'));
    }
    return ok;
}

void aqw_value(aq_buf_t *b, const char *payload, size_t len)
{
    if (looks_json(payload, len)) {
        aq_buf_mem(b, payload, len);
    } else {
        /* chuoi tran: thoat '"' '\\' va bo ky tu dieu khien */
        aq_buf_char(b, '"');
        for (size_t i = 0U; i < len; i++) {
            char c = payload[i];
            if ((c == '"') || (c == '\\')) {
                aq_buf_char(b, '\\');
                aq_buf_char(b, c);
            } else if ((unsigned char)c >= 0x20U) {
                aq_buf_char(b, c);
            } else {
                /* bo qua ky tu dieu khien */
            }
        }
        aq_buf_char(b, '"');
    }
}

void aqw_frame(aq_buf_t *b, const char *topic, const char *payload, size_t len)
{
    aq_buf_str(b, "{\"topic\":\"");
    aq_buf_str(b, topic);              /* topic da qua aqv_topic_ok: khong co '"' */
    aq_buf_str(b, "\",\"data\":");
    aqw_value(b, payload, len);
    aq_buf_char(b, '}');
}

void aqw_snapshot(aq_buf_t *b, const aqbus_core_t *bus, bool broker_up)
{
    aq_buf_str(b, "{\"topics\":{");
    for (uint32_t i = 0U; i < bus->n_slot; i++) {
        const aqbus_slot_t *s = &bus->slot[i];
        if (i > 0U) {
            aq_buf_char(b, ',');
        }
        aq_buf_char(b, '"');
        aq_buf_str(b, s->topic);
        aq_buf_str(b, "\":");
        aqw_value(b, s->payload, s->len);
    }
    aq_buf_str(b, "},\"broker\":");
    aq_buf_str(b, broker_up ? "true" : "false");
    aq_buf_char(b, '}');
}
