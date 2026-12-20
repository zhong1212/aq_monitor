#include <stdio.h>

#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "esp_heap_caps.h"
#include "esp_lcd_panel_io.h"
#include "esp_lcd_panel_ops.h"
#include "esp_lcd_panel_vendor.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "lcd_gfx.h"

#define LCD_HOST SPI2_HOST
#define LCD_PIN_SCLK 12
#define LCD_PIN_MOSI 11
#define LCD_PIN_CS 10
#define LCD_PIN_DC 13
#define LCD_PIN_RST 14
#define LCD_PIN_BLK 21
#define LCD_PCLK_HZ (40 * 1000 * 1000)
#define LCD_X_GAP 34
#define LCD_Y_GAP 0
#define LCD_INVERT true
#define LCD_MIRROR_X false
#define LCD_MIRROR_Y false

static esp_lcd_panel_handle_t s_panel;
static uint16_t *s_dma_buf;
static SemaphoreHandle_t s_done;
static bool s_ready;

static bool on_done(esp_lcd_panel_io_handle_t io, esp_lcd_panel_io_event_data_t *e, void *ctx)
{
    BaseType_t woken = pdFALSE;
    (void)io;
    (void)e;
    (void)ctx;
    xSemaphoreGiveFromISR(s_done, &woken);
    return woken == pdTRUE;
}

bool lcd_hw_init(void)
{
    esp_lcd_panel_io_handle_t io = NULL;
    gpio_config_t blk = {
        .pin_bit_mask = 1ULL << LCD_PIN_BLK,
        .mode = GPIO_MODE_OUTPUT,
    };
    spi_bus_config_t bus = {
        .sclk_io_num = LCD_PIN_SCLK,
        .mosi_io_num = LCD_PIN_MOSI,
        .miso_io_num = -1,
        .quadwp_io_num = -1,
        .quadhd_io_num = -1,
        .max_transfer_sz = LCD_W * LCD_BAND_MAX * 2 + 16,
    };
    esp_lcd_panel_io_spi_config_t io_cfg = {
        .dc_gpio_num = LCD_PIN_DC,
        .cs_gpio_num = LCD_PIN_CS,
        .pclk_hz = LCD_PCLK_HZ,
        .lcd_cmd_bits = 8,
        .lcd_param_bits = 8,
        .spi_mode = 0,
        .trans_queue_depth = 4,
        .on_color_trans_done = on_done,
    };
    esp_lcd_panel_dev_config_t dev = {
        .reset_gpio_num = LCD_PIN_RST,
        .rgb_ele_order = LCD_RGB_ELEMENT_ORDER_RGB,
        .bits_per_pixel = 16,
    };
    gpio_config(&blk);
    gpio_set_level(LCD_PIN_BLK, 0);
    s_done = xSemaphoreCreateBinary();
    s_dma_buf = heap_caps_malloc((size_t)LCD_W * LCD_BAND_MAX * 2, MALLOC_CAP_DMA | MALLOC_CAP_INTERNAL);
    if (s_done == NULL || s_dma_buf == NULL) {
        printf("INFO,LCD khong du bo nho\n");
        return false;
    }
    xSemaphoreGive(s_done);
    if (spi_bus_initialize(LCD_HOST, &bus, SPI_DMA_CH_AUTO) != ESP_OK ||
        esp_lcd_new_panel_io_spi((esp_lcd_spi_bus_handle_t)LCD_HOST, &io_cfg, &io) != ESP_OK ||
        esp_lcd_new_panel_st7789(io, &dev, &s_panel) != ESP_OK) {
        printf("INFO,LCD khoi tao SPI that bai\n");
        return false;
    }
    esp_lcd_panel_reset(s_panel);
    esp_lcd_panel_init(s_panel);
    esp_lcd_panel_invert_color(s_panel, LCD_INVERT);
    esp_lcd_panel_set_gap(s_panel, LCD_X_GAP, LCD_Y_GAP);
    esp_lcd_panel_mirror(s_panel, LCD_MIRROR_X, LCD_MIRROR_Y);
    esp_lcd_panel_disp_on_off(s_panel, true);
    s_ready = true;
    lcd_band_begin(0, LCD_BAND_MAX, 0);
    lcd_band_end();
    for (int y = LCD_BAND_MAX; y < LCD_H; y += LCD_BAND_MAX) {
        lcd_band_begin(y, LCD_H - y < LCD_BAND_MAX ? LCD_H - y : LCD_BAND_MAX, 0);
        lcd_band_end();
    }
    gpio_set_level(LCD_PIN_BLK, 1);
    printf("INFO,LCD ST7789 172x320 san sang\n");
    return true;
}

uint16_t *lcd_hw_buffer(void)
{
    if (s_ready) {
        xSemaphoreTake(s_done, portMAX_DELAY);
        xSemaphoreGive(s_done);
    }
    return s_dma_buf;
}

void lcd_hw_flush(int y, int h, const uint16_t *buf)
{
    if (!s_ready) {
        return;
    }
    xSemaphoreTake(s_done, portMAX_DELAY);
    esp_lcd_panel_draw_bitmap(s_panel, 0, y, LCD_W, y + h, buf);
}
