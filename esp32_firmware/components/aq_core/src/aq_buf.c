/*
 * aq_buf.c - Bo dem chuoi co gioi han (MISRA C:2012)
 */
#include "aq_buf.h"

void aq_buf_init(aq_buf_t *b, char *mem, size_t cap)
{
    if (b != NULL) {
        b->data = mem;
        b->cap = cap;
        b->len = 0U;
        b->overflow = false;
        if ((mem != NULL) && (cap > 0U)) {
            mem[0] = '\0';
        } else {
            b->cap = 0U;
            b->overflow = true;
        }
    }
}

void aq_buf_char(aq_buf_t *b, char ch)
{
    if ((b != NULL) && (b->cap > 0U)) {
        if ((b->len + 1U) < b->cap) {
            b->data[b->len] = ch;
            b->len++;
            b->data[b->len] = '\0';
        } else {
            b->overflow = true;
        }
    }
}

void aq_buf_mem(aq_buf_t *b, const char *src, size_t n)
{
    if ((b != NULL) && (src != NULL)) {
        for (size_t i = 0U; i < n; i++) {
            aq_buf_char(b, src[i]);
        }
    }
}

void aq_buf_str(aq_buf_t *b, const char *s)
{
    if ((b != NULL) && (s != NULL)) {
        size_t i = 0U;
        while (s[i] != '\0') {
            aq_buf_char(b, s[i]);
            i++;
        }
    }
}

void aq_buf_u32(aq_buf_t *b, uint32_t v, uint32_t width)
{
    static const char DIGITS[] = "0123456789";
    char     digits[10];
    uint32_t n = 0U;
    uint32_t x = v;

    do {
        digits[n] = DIGITS[x % 10U];
        n++;
        x /= 10U;
    } while ((x > 0U) && (n < 10U));

    for (uint32_t i = n; i < width; i++) {
        aq_buf_char(b, '0');
    }
    while (n > 0U) {
        n--;
        aq_buf_char(b, digits[n]);
    }
}

void aq_buf_i32(aq_buf_t *b, int32_t v)
{
    uint32_t mag;
    if (v < 0) {
        aq_buf_char(b, '-');
        /* -(v+1)+1 tranh tran so khi v = INT32_MIN */
        mag = (uint32_t)(-(v + 1)) + 1U;
    } else {
        mag = (uint32_t)v;
    }
    aq_buf_u32(b, mag, 1U);
}

void aq_buf_fixed(aq_buf_t *b, int32_t v, uint32_t dec)
{
    uint32_t mag;
    uint32_t scale = 1U;
    uint32_t d = (dec > 9U) ? 9U : dec;

    for (uint32_t i = 0U; i < d; i++) {
        scale *= 10U;
    }
    if (v < 0) {
        aq_buf_char(b, '-');
        mag = (uint32_t)(-(v + 1)) + 1U;
    } else {
        mag = (uint32_t)v;
    }
    aq_buf_u32(b, mag / scale, 1U);
    if (d > 0U) {
        aq_buf_char(b, '.');
        aq_buf_u32(b, mag % scale, d);
    }
}

/* Ngay dan su tu so ngay ke tu 1970-01-01 (thuat toan "civil_from_days",
 * chi dung so nguyen khong dau; dung cho moi ngay tu 1970 den 2106). */
void aq_buf_iso_vn(aq_buf_t *b, uint32_t epoch_s)
{
    static const uint32_t VN_OFFSET_S = 7U * 3600U;
    static const uint32_t DAY_S = 86400U;
    const uint64_t t   = (uint64_t)epoch_s + (uint64_t)VN_OFFSET_S;
    const uint32_t day = (uint32_t)(t / (uint64_t)DAY_S);
    const uint32_t sod = (uint32_t)(t % (uint64_t)DAY_S);
    const uint32_t z   = day + 719468U;          /* so ngay ke tu 0000-03-01 */
    const uint32_t era = z / 146097U;             /* chu ky 400 nam */
    const uint32_t doe = z - (era * 146097U);
    const uint32_t yoe = (doe - (doe / 1460U) + (doe / 36524U) - (doe / 146096U)) / 365U;
    const uint32_t doy = doe - ((365U * yoe) + (yoe / 4U) - (yoe / 100U));
    const uint32_t mp  = ((5U * doy) + 2U) / 153U;
    const uint32_t dd  = (doy - (((153U * mp) + 2U) / 5U)) + 1U;
    const uint32_t mm  = (mp < 10U) ? (mp + 3U) : (mp - 9U);
    const uint32_t yy  = (yoe + (era * 400U)) + ((mm <= 2U) ? 1U : 0U);

    aq_buf_u32(b, yy, 4U);
    aq_buf_char(b, '-');
    aq_buf_u32(b, mm, 2U);
    aq_buf_char(b, '-');
    aq_buf_u32(b, dd, 2U);
    aq_buf_char(b, 'T');
    aq_buf_u32(b, sod / 3600U, 2U);
    aq_buf_char(b, ':');
    aq_buf_u32(b, (sod % 3600U) / 60U, 2U);
    aq_buf_char(b, ':');
    aq_buf_u32(b, sod % 60U, 2U);
    aq_buf_str(b, "+07:00");
}

bool aq_buf_ok(const aq_buf_t *b)
{
    bool ok = false;
    if (b != NULL) {
        ok = (b->overflow == false);
    }
    return ok;
}

size_t aq_strnlen(const char *s, size_t max)
{
    size_t n = 0U;
    if (s != NULL) {
        while ((n < max) && (s[n] != '\0')) {
            n++;
        }
    }
    return n;
}

bool aq_streq(const char *a, const char *b)
{
    bool eq = false;
    if ((a != NULL) && (b != NULL)) {
        size_t i = 0U;
        while ((a[i] != '\0') && (a[i] == b[i])) {
            i++;
        }
        eq = (a[i] == b[i]);
    }
    return eq;
}

bool aq_starts_with(const char *s, const char *prefix)
{
    bool ok = false;
    if ((s != NULL) && (prefix != NULL)) {
        size_t i = 0U;
        while ((prefix[i] != '\0') && (s[i] == prefix[i])) {
            i++;
        }
        ok = (prefix[i] == '\0');
    }
    return ok;
}
