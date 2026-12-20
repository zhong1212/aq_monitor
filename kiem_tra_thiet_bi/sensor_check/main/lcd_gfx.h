#pragma once
#include <stdbool.h>
#include <stdint.h>

#include "font_data.h"

#define LCD_W 172
#define LCD_H 320
#define LCD_BAND_MAX 130
#define RGB565(r, g, b) ((uint16_t)((((r) & 0xF8) << 8) | (((g) & 0xFC) << 3) | ((b) >> 3)))

bool lcd_hw_init(void);
uint16_t *lcd_hw_buffer(void);
void lcd_hw_flush(int y, int h, const uint16_t *buf);

void lcd_band_begin(int y, int h, uint16_t bg);
void lcd_band_rect(int x, int y, int w, int h, uint16_t color);
void lcd_band_text(int x, int y, const char *s, const lcd_font_t *f, uint16_t fg);
void lcd_band_text_center(int y, const char *s, const lcd_font_t *f, uint16_t fg);
void lcd_band_end(void);
