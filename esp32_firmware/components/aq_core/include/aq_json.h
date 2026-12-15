/*
 * aq_json.h - Doc vai truong tu mot doi tuong JSON phang (MISRA C:2012)
 * Chi phuc vu payload do nhom tu sinh (aq/sensor/minute, body POST nho).
 * Khong phai bo phan tich JSON day du: khong ho tro doi tuong long nhau
 * cung ten khoa. Sai dinh dang -> tra false, khong ghi ra ngoai.
 */
#ifndef AQ_JSON_H
#define AQ_JSON_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* "key":"value" -> chep value (khong chua '\\' '"') vao out[cap]. */
bool aqj_str(const char *js, size_t len, const char *key, char *out, size_t cap);
/* "key":12.34 -> *out = 123 (x10, cat phan le). Chap nhan dau '-'. */
bool aqj_x10(const char *js, size_t len, const char *key, int32_t *out);
/* "key":true|false */
bool aqj_bool(const char *js, size_t len, const char *key, bool *out);

#endif /* AQ_JSON_H */
