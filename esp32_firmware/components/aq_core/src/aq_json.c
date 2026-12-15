/*
 * aq_json.c - Doc truong JSON phang (MISRA C:2012)
 */
#include "aq_json.h"
#include "aq_buf.h"

/* Tra ve vi tri ngay sau dau ':' (da bo khoang trang) cua "key", hoac len. */
static size_t value_at(const char *js, size_t len, const char *key)
{
    size_t klen = aq_strnlen(key, 32U);
    size_t pos = len;
    for (size_t i = 0U; ((i + klen + 2U) < len) && (pos == len); i++) {
        if ((js[i] == '"') && (js[i + klen + 1U] == '"')) {
            bool same = true;
            for (size_t k = 0U; (k < klen) && same; k++) {
                same = (js[i + 1U + k] == key[k]);
            }
            if (same) {
                size_t j = i + klen + 2U;
                while ((j < len) && (js[j] == ' ')) {
                    j++;
                }
                if ((j < len) && (js[j] == ':')) {
                    j++;
                    while ((j < len) && (js[j] == ' ')) {
                        j++;
                    }
                    pos = j;
                }
            }
        }
    }
    return pos;
}

bool aqj_str(const char *js, size_t len, const char *key, char *out, size_t cap)
{
    bool   ok = false;
    size_t p = value_at(js, len, key);
    if ((p < len) && (js[p] == '"') && (cap > 0U)) {
        size_t n = 0U;
        size_t i = p + 1U;
        bool   bad = false;
        while ((i < len) && (js[i] != '"') && !bad) {
            if ((js[i] == '\\') || ((n + 1U) >= cap)) {
                bad = true;
            } else {
                out[n] = js[i];
                n++;
                i++;
            }
        }
        if (!bad && (i < len)) {
            out[n] = '\0';
            ok = true;
        }
    }
    return ok;
}

bool aqj_x10(const char *js, size_t len, const char *key, int32_t *out)
{
    bool    ok = false;
    size_t  p = value_at(js, len, key);
    bool    neg = false;
    int32_t ip = 0;
    int32_t frac = 0;
    bool    digit = false;

    if ((p < len) && (js[p] == '-')) {
        neg = true;
        p++;
    }
    while ((p < len) && (js[p] >= '0') && (js[p] <= '9') && (ip < 100000)) {
        ip = (ip * 10) + ((int32_t)js[p] - (int32_t)'0');
        digit = true;
        p++;
    }
    if ((p < len) && (js[p] == '.') && ((p + 1U) < len) && (js[p + 1U] >= '0') && (js[p + 1U] <= '9')) {
        frac = (int32_t)js[p + 1U] - (int32_t)'0';
    }
    if (digit && (ip < 100000)) {
        int32_t v = (ip * 10) + frac;
        *out = neg ? -v : v;
        ok = true;
    }
    return ok;
}

bool aqj_bool(const char *js, size_t len, const char *key, bool *out)
{
    bool   ok = false;
    size_t p = value_at(js, len, key);
    if (((p + 4U) <= len) && (js[p] == 't') && (js[p + 1U] == 'r') && (js[p + 2U] == 'u') && (js[p + 3U] == 'e')) {
        *out = true;
        ok = true;
    } else if (((p + 5U) <= len) && (js[p] == 'f') && (js[p + 1U] == 'a') && (js[p + 2U] == 'l')
               && (js[p + 3U] == 's') && (js[p + 4U] == 'e')) {
        *out = false;
        ok = true;
    } else {
        /* khong phai true/false */
    }
    return ok;
}
