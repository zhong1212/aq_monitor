#include "ui.h"

#include <math.h>
#include <stdio.h>
#include <string.h>

#include "lcd_gfx.h"

#define C_WHITE RGB565(255, 255, 255)
#define C_BLACK RGB565(0, 0, 0)
#define C_BG RGB565(0, 0, 0)
#define C_HEAD RGB565(24, 28, 34)
#define C_CARD RGB565(40, 46, 56)
#define C_GREY RGB565(150, 158, 170)
#define C_BAD RGB565(214, 43, 43)
#define C_INFO RGB565(60, 110, 200)

#define CARD_X 6
#define CARD_W (LCD_W - 2 * CARD_X)

static const uint16_t LEVEL_COLOR[6] = {
    RGB565(0x2e, 0x9e, 0x44),
    RGB565(0xe6, 0xb8, 0x00),
    RGB565(0xf0, 0x7f, 0x13),
    RGB565(0xd6, 0x2b, 0x2b),
    RGB565(0x7b, 0x3f, 0xa0),
    RGB565(0x7e, 0x1f, 0x2a),
};

static const char *const LEVEL_NAME[6] = {
    "Tot", "Trung binh", "Kem", "Xau", "Rat xau", "Nguy hai",
};

static const float PM25_BOUNDS[5] = { 9.0f, 35.4f, 55.4f, 125.4f, 225.4f };
static const float PM10_BOUNDS[5] = { 54.0f, 154.0f, 254.0f, 354.0f, 424.0f };
static const float CO2_BOUNDS[5] = { 799.0f, 1000.0f, 1500.0f, 2000.0f, 5000.0f };

static int level_of(float v, const float *b)
{
    for (int i = 0; i < 5; i++) {
        if (v <= b[i]) {
            return i;
        }
    }
    return 5;
}

int ui_level_pm25(float v)
{
    return level_of(v, PM25_BOUNDS);
}

int ui_level_pm10(float v)
{
    return level_of(v, PM10_BOUNDS);
}

int ui_level_co2(float v)
{
    return level_of(v, CO2_BOUNDS);
}

static uint16_t text_on(int level)
{
    return level == 1 ? C_BLACK : C_WHITE;
}

static void text_right(int right, int y, const char *s, const lcd_font_t *f, uint16_t fg)
{
    lcd_band_text(right - (int)strlen(s) * f->w, y, s, f, fg);
}

static void draw_header(const ui_data_t *d)
{
    char line[24];
    int bad = (d->pms_ok ? 0 : 1) + (d->scd_ok ? 0 : 1) + (d->sht_ok ? 0 : 1);
    lcd_band_begin(0, 34, C_BG);
    lcd_band_rect(0, 0, LCD_W, 26, C_HEAD);
    if (!d->mark && d->alarm != 1 && d->net[0] != '\0' && d->phase % 2 == 1) {
        lcd_band_text(6, 5, d->net, &f16, C_WHITE);
        lcd_band_end();
        return;
    }
    lcd_band_text(6, 5, "AirGuard-E9", &f16, C_WHITE);
    if (d->mark) {
        lcd_band_rect(LCD_W - 76, 0, 76, 26, C_INFO);
        text_right(LCD_W - 6, 5, "DANH DAU", &f16, C_WHITE);
    } else if (d->alarm == 1) {
        lcd_band_rect(LCD_W - 76, 0, 76, 26, C_BAD);
        text_right(LCD_W - 6, 5, "CANH BAO", &f16, C_WHITE);
    } else if (d->alarm == 2) {
        lcd_band_rect(LCD_W - 76, 0, 76, 26, C_INFO);
        text_right(LCD_W - 6, 5, "TAT COI", &f16, C_WHITE);
    } else if (bad > 0 && !d->warmup) {
        if (bad == 1) {
            snprintf(line, sizeof line, "Loi %s", !d->pms_ok ? "PMS" : (!d->scd_ok ? "SCD" : "SHT"));
        } else {
            snprintf(line, sizeof line, "Loi %d CB", bad);
        }
        lcd_band_rect(LCD_W - 70, 0, 70, 26, C_BAD);
        text_right(LCD_W - 6, 5, line, &f16, C_WHITE);
    }
    lcd_band_end();
}

static void dust_row(int y, const char *label, float v, bool ok, uint16_t fg)
{
    char val[12];
    if (ok && !isnan(v)) {
        snprintf(val, sizeof val, "%.0f", (double)v);
    } else {
        snprintf(val, sizeof val, "--");
    }
    lcd_band_text(CARD_X + 10, y + 5, label, &f16, fg);
    text_right(CARD_X + CARD_W - 10, y, val, &f24, fg);
}

static void draw_dust(const ui_data_t *d)
{
    int lv = -1;
    uint16_t bg = C_CARD;
    uint16_t fg = C_WHITE;
    if (d->pms_ok) {
        int a = level_of(d->pm25, PM25_BOUNDS);
        int b = level_of(d->pm10, PM10_BOUNDS);
        lv = a > b ? a : b;
        bg = LEVEL_COLOR[lv];
        fg = text_on(lv);
    }
    lcd_band_begin(34, 130, C_BG);
    lcd_band_rect(CARD_X, 0, CARD_W, 130, bg);
    lcd_band_text(CARD_X + 10, 6, "BUI MIN", &f16, fg);
    text_right(CARD_X + CARD_W - 10, 6, "ug/m3", &f16, fg);
    lcd_band_rect(CARD_X + 10, 26, CARD_W - 20, 1, fg);
    dust_row(32, "PM1", d->pm1, d->pms_ok, fg);
    dust_row(58, "PM2.5", d->pm25, d->pms_ok, fg);
    dust_row(84, "PM10", d->pm10, d->pms_ok, fg);
    if (lv >= 0) {
        lcd_band_text_center(110, LEVEL_NAME[lv], &f16, fg);
    } else if (d->warmup) {
        lcd_band_text_center(110, "Dang khoi dong", &f16, fg);
    } else {
        lcd_band_text_center(110, "Loi cam bien", &f16, fg);
    }
    lcd_band_end();
}

static void draw_co2(const ui_data_t *d)
{
    char val[12];
    int lv = d->scd_ok ? level_of(d->co2, CO2_BOUNDS) : -1;
    uint16_t bg = lv >= 0 ? LEVEL_COLOR[lv] : C_CARD;
    uint16_t fg = lv >= 0 ? text_on(lv) : C_WHITE;
    lcd_band_begin(164, 98, C_BG);
    lcd_band_rect(CARD_X, 8, CARD_W, 90, bg);
    lcd_band_text(CARD_X + 10, 14, "CO2", &f16, fg);
    text_right(CARD_X + CARD_W - 10, 14, "ppm", &f16, fg);
    if (lv >= 0) {
        snprintf(val, sizeof val, "%.0f", (double)d->co2);
    } else {
        snprintf(val, sizeof val, "--");
    }
    lcd_band_text_center(32, val, &f40, fg);
    lcd_band_text_center(76, lv >= 0 ? LEVEL_NAME[lv] : "Loi cam bien", &f16, fg);
    lcd_band_end();
}

static void draw_climate(const ui_data_t *d)
{
    char a[12];
    char b[12];
    if (!isnan(d->temp)) {
        snprintf(a, sizeof a, "%.1fC", (double)d->temp);
    } else {
        snprintf(a, sizeof a, "--");
    }
    if (!isnan(d->rh)) {
        snprintf(b, sizeof b, "%.0f%%", (double)d->rh);
    } else {
        snprintf(b, sizeof b, "--");
    }
    lcd_band_begin(262, 58, C_BG);
    lcd_band_rect(CARD_X, 8, CARD_W, 44, C_CARD);
    lcd_band_text(CARD_X + 10, 18, a, &f24, C_WHITE);
    text_right(CARD_X + CARD_W - 10, 18, b, &f24, C_WHITE);
    lcd_band_end();
}

void ui_draw(const ui_data_t *d)
{
    draw_header(d);
    draw_dust(d);
    draw_co2(d);
    draw_climate(d);
}
