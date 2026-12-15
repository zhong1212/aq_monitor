/*
 * aq_bus_core.c - Bus noi bo, phan logic thuan C (MISRA C:2012)
 */
#include "aq_bus_core.h"
#include "aq_buf.h"

void aqbus_core_init(aqbus_core_t *bus)
{
    if (bus != NULL) {
        bus->n_slot = 0U;
        bus->n_sink = 0U;
        bus->n_pub = 0U;
        bus->n_drop = 0U;
        bus->n_dup = 0U;
    }
}

bool aqbus_core_add_sink(aqbus_core_t *bus, uint32_t id, aqbus_sink_fn fn, void *ctx)
{
    bool ok = false;
    if ((bus != NULL) && (fn != NULL) && (bus->n_sink < AQBUS_MAX_SINKS)) {
        bus->sink[bus->n_sink].fn = fn;
        bus->sink[bus->n_sink].ctx = ctx;
        bus->sink[bus->n_sink].id = id;
        bus->n_sink++;
        ok = true;
    }
    return ok;
}

static aqbus_slot_t *slot_of(aqbus_core_t *bus, const char *topic, bool create)
{
    aqbus_slot_t *hit = NULL;
    for (uint32_t i = 0U; (i < bus->n_slot) && (hit == NULL); i++) {
        if (aq_streq(bus->slot[i].topic, topic)) {
            hit = &bus->slot[i];
        }
    }
    if ((hit == NULL) && create && (bus->n_slot < AQBUS_MAX_TOPICS)) {
        hit = &bus->slot[bus->n_slot];
        aq_buf_t b;
        aq_buf_init(&b, hit->topic, sizeof(hit->topic));
        aq_buf_str(&b, topic);
        hit->len = 0U;
        hit->payload[0] = '\0';
        hit->retain = false;
        bus->n_slot++;
    }
    return hit;
}

static bool same_payload(const aqbus_slot_t *s, const char *payload, size_t len)
{
    bool same = (s->len == len);
    for (size_t i = 0U; (i < len) && same; i++) {
        if (s->payload[i] != payload[i]) {
            same = false;
        }
    }
    return same;
}

aqbus_rc_t aqbus_core_publish(aqbus_core_t *bus, uint32_t src_id, const char *topic,
                              const char *payload, size_t len, uint8_t qos, bool retain)
{
    aqbus_rc_t    rc = AQBUS_OK;
    aqbus_slot_t *s = NULL;

    if ((bus == NULL) || (payload == NULL) || !aqv_topic_ok(topic)) {
        rc = AQBUS_EBADTOPIC;
    } else if (len > AQBUS_MAX_PAYLOAD) {
        rc = AQBUS_ETOOBIG;
    } else {
        s = slot_of(bus, topic, true);
        if (s == NULL) {
            rc = AQBUS_EFULL;
        } else if (s->retain && same_payload(s, payload, len)) {
            /* Topic trang thai, noi dung khong doi -> bo qua. Khong xet co retain
             * cua ban tin den: broker chuyen tiep truc tiep voi retain = 0
             * (MQTT 3.1.1 muc 3.3.1.3), nen ban doi lai van phai bi chan. */
            rc = AQBUS_UNCHANGED;
        } else {
            for (size_t i = 0U; i < len; i++) {
                s->payload[i] = payload[i];
            }
            s->payload[len] = '\0';
            s->len = len;
            s->retain = s->retain || retain;   /* da la topic retain thi giu */
        }
    }

    if (rc == AQBUS_OK) {
        bus->n_pub++;
        for (uint32_t i = 0U; i < bus->n_sink; i++) {
            if (bus->sink[i].id != src_id) {
                bus->sink[i].fn(bus->sink[i].ctx, s->topic, s->payload, s->len, qos, retain);
            }
        }
    } else if (rc == AQBUS_UNCHANGED) {
        bus->n_dup++;
    } else if (bus != NULL) {
        bus->n_drop++;
    } else {
        /* bus NULL: khong co gi de dem */
    }
    return rc;
}

const aqbus_slot_t *aqbus_core_find(const aqbus_core_t *bus, const char *topic)
{
    const aqbus_slot_t *hit = NULL;
    if ((bus != NULL) && (topic != NULL)) {
        for (uint32_t i = 0U; (i < bus->n_slot) && (hit == NULL); i++) {
            if (aq_streq(bus->slot[i].topic, topic)) {
                hit = &bus->slot[i];
            }
        }
    }
    return hit;
}
