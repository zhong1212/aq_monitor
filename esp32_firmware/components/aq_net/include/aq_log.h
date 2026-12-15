/*
 * aq_log.h - Ghi log qua ham co so doi so co dinh (khong goi variadic truc tiep).
 * Macro ESP_LOGx cua ESP-IDF chi duoc goi trong aq_log.c (ngoai le DEV-08).
 */
#ifndef AQ_LOG_H
#define AQ_LOG_H

#include <stdint.h>

void aq_log_info(const char *tag, const char *msg);
void aq_log_warn(const char *tag, const char *msg);
void aq_log_error(const char *tag, const char *msg);
void aq_log_debug(const char *tag, const char *msg);
/* "<msg> <v>" - vi du thoi gian cho ket noi lai. */
void aq_log_warn_u32(const char *tag, const char *msg, uint32_t v);

#endif /* AQ_LOG_H */
