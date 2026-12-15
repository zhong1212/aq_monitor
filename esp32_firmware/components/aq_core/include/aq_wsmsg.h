/*
 * aq_wsmsg.h - Dong goi ban tin day xuong trinh duyet (MISRA C:2012)
 *
 * Moi khung WebSocket: {"topic":"aq/...","data":<payload>}
 * payload la JSON hop le -> nhung nguyen van; neu khong bat dau bang '{' '['
 * hoac chu so (vd "online") -> boc thanh chuoi "..." de JSON van hop le.
 * Snapshot khi mo WS / tra loi /api/latest:
 *   {"topics":{"aq/...":<payload>,...},"broker":true|false}
 */
#ifndef AQ_WSMSG_H
#define AQ_WSMSG_H

#include <stdbool.h>
#include <stddef.h>
#include "aq_buf.h"
#include "aq_bus_core.h"

void aqw_value(aq_buf_t *b, const char *payload, size_t len);
void aqw_frame(aq_buf_t *b, const char *topic, const char *payload, size_t len);
void aqw_snapshot(aq_buf_t *b, const aqbus_core_t *bus, bool broker_up);

#endif /* AQ_WSMSG_H */
