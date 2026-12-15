/*
 * web_server.h - Dashboard + REST + WebSocket chay ngay tren ESP32-S3
 */
#ifndef WEB_SERVER_H
#define WEB_SERVER_H

#include "aq_api.h"

/* api: ngu canh dung chung voi sink luu lich su (da dang ky vao bus). */
void web_server_start(aq_api_t *api);

#endif /* WEB_SERVER_H */
