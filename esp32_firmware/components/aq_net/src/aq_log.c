/*
 * aq_log.c - Lop boc ESP_LOGx (MISRA C:2012).
 * DEV-08: macro ESP_LOGx cua ESP-IDF so sanh muc log (enum) voi hang so int
 * ben trong macro (Rule 10.4) - chi xuat hien o file nay. Ham log cua IDF la
 * variadic; nhom chi goi no qua cac ham co so doi so co dinh ben duoi.
 */
#include "aq_log.h"
#include "esp_log.h"

void aq_log_info(const char *tag, const char *msg)
{
    /* cppcheck-suppress misra-c2012-10.4 ; DEV-08 */
    ESP_LOGI(tag, "%s", msg);
}

void aq_log_warn(const char *tag, const char *msg)
{
    /* cppcheck-suppress misra-c2012-10.4 ; DEV-08 */
    ESP_LOGW(tag, "%s", msg);
}

void aq_log_error(const char *tag, const char *msg)
{
    /* cppcheck-suppress misra-c2012-10.4 ; DEV-08 */
    ESP_LOGE(tag, "%s", msg);
}

void aq_log_debug(const char *tag, const char *msg)
{
    /* cppcheck-suppress misra-c2012-10.4 ; DEV-08 */
    ESP_LOGD(tag, "%s", msg);
}

void aq_log_warn_u32(const char *tag, const char *msg, uint32_t v)
{
    /* cppcheck-suppress misra-c2012-10.4 ; DEV-08 */
    ESP_LOGW(tag, "%s %lu", msg, (unsigned long)v);
}
