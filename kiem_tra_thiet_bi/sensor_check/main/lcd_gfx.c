#include "lcd_gfx.h"

#include <string.h>

static uint16_t *s_buf;
static int s_y;
static int s_h;

static uint16_t swap16(uint16_t c)
{
    return (uint16_t)((c << 8) | (c >> 8));
}

void lcd_band_begin(int y, int h, uint16_t bg)
{
    uint16_t c = swap16(bg);
    s_buf = lcd_hw_buffer();
    s_y = y;
    s_h = h > LCD_BAND_MAX ? LCD_BAND_MAX : h;
    for (int i = 0; i < LCD_W * s_h; i++) {
        s_buf[i] = c;
    }
}

void lcd_band_rect(int x, int y, int w, int h, uint16_t color)
{
    uint16_t c = swap16(color);
    for (int yy = y; yy < y + h; yy++) {
        if (yy < 0 || yy >= s_h) {
            continue;
        }
        for (int xx = x; xx < x + w; xx++) {
            if (xx >= 0 && xx < LCD_W) {
                s_buf[yy * LCD_W + xx] = c;
            }
        }
    }
}

void lcd_band_text(int x, int y, const char *s, const lcd_font_t *f, uint16_t fg)
{
    uint16_t c = swap16(fg);
    int bpr = (f->w + 7) / 8;
    for (; *s != '\0'; s++, x += f->w) {
        int ch = (unsigned char)*s;
        if (ch < 32 || ch > 126) {
            ch = '?';
        }
        const uint8_t *g = f->data + (size_t)(ch - 32) * (size_t)(bpr * f->h);
        for (int r = 0; r < f->h; r++) {
            int py = y + r;
            if (py < 0 || py >= s_h) {
                continue;
            }
            for (int col = 0; col < f->w; col++) {
                int px = x + col;
                if (px < 0 || px >= LCD_W) {
                    continue;
                }
                if (g[r * bpr + col / 8] & (0x80 >> (col % 8))) {
                    s_buf[py * LCD_W + px] = c;
                }
            }
        }
    }
}

void lcd_band_text_center(int y, const char *s, const lcd_font_t *f, uint16_t fg)
{
    int w = (int)strlen(s) * f->w;
    lcd_band_text((LCD_W - w) / 2, y, s, f, fg);
}

void lcd_band_end(void)
{
    lcd_hw_flush(s_y, s_h, s_buf);
}
