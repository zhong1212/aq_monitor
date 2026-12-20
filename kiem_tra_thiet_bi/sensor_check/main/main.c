#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "driver/ledc.h"
#include "driver/uart.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "lcd_gfx.h"
#include "net.h"
#include "nvs_flash.h"
#include "store.h"
#include "ui.h"
#include "web.h"

#define FW_VERSION "airguard 2.0"

#define PMS_UART UART_NUM_1
#define PMS_RX_PIN 17
#define PMS_TX_PIN 18

#define I2C_SDA_PIN 8
#define I2C_SCL_PIN 9
#define SCD41_ADDR 0x62
#define SHT31_ADDR_A 0x44
#define SHT31_ADDR_B 0x45

#define LED_R_PIN 5
#define LED_G_PIN 6
#define LED_B_PIN 7
#define LED_ON 1
#define BTN_PIN 1

#define BUZZER_PIN 4
#define BUZZER_ON_LEVEL 1
#define BUZZER_PWM_HZ 2700
#define ALARM_TEST 0
#define ALARM_LEVEL 2
#define BTN_LONG_MS 1500
#if ALARM_TEST
#define ALARM_CO2_PPM 900.0f
#else
#define ALARM_CO2_PPM 0.0f
#endif

#define PERIOD_MS 5000
#define PMS_MAX_AGE_US 5000000LL
#define SCD_MAX_AGE_US 12000000LL

typedef struct {
    float pm1;
    float pm25;
    float pm10;
    float pm25_cf1;
    int64_t t_us;
    uint32_t frames;
    uint32_t bad;
} pms_data_t;

typedef struct {
    float co2;
    float temp;
    float rh;
    int64_t t_us;
    uint32_t crc_bad;
} scd_data_t;

static pms_data_t s_pms;
static portMUX_TYPE s_pms_mux = portMUX_INITIALIZER_UNLOCKED;
static scd_data_t s_scd;
static i2c_master_bus_handle_t s_bus;
static i2c_master_dev_handle_t s_scd_dev;
static i2c_master_dev_handle_t s_sht_dev;
static bool s_scd_found;
static bool s_sht_found;
static uint8_t s_sht_addr;
static volatile bool s_mark;
static volatile int s_alarm;
static volatile bool s_armed = true;
static volatile bool s_over;
static bool s_lcd_ok;

static uint8_t crc8(const uint8_t *data, int len)
{
    uint8_t crc = 0xFF;
    for (int i = 0; i < len; i++) {
        crc ^= data[i];
        for (int b = 0; b < 8; b++) {
            crc = (crc & 0x80) ? (uint8_t)((crc << 1) ^ 0x31) : (uint8_t)(crc << 1);
        }
    }
    return crc;
}

static float now_s(void)
{
    return (float)esp_timer_get_time() / 1e6f;
}

static void led_set(int r, int g, int b)
{
    gpio_set_level(LED_R_PIN, r ? LED_ON : !LED_ON);
    gpio_set_level(LED_G_PIN, g ? LED_ON : !LED_ON);
    gpio_set_level(LED_B_PIN, b ? LED_ON : !LED_ON);
}

static volatile uint32_t s_pms_bytes;
static int s_pms_rx = PMS_RX_PIN;
static int s_pms_tx = PMS_TX_PIN;

static void pms_check_swap(int64_t *last_ok, uint32_t *bytes_at_check)
{
    int64_t now = esp_timer_get_time();
    if (now - *last_ok < 10000000LL) {
        return;
    }
    uint32_t got = s_pms_bytes - *bytes_at_check;
    if (got == 0U) {
        printf("INFO,PMS khong gui byte nao tren RX=GPIO%d trong 10 s (kiem tra nguon 5V, quat PMS co quay, chan SET)\n", s_pms_rx);
    } else {
        printf("INFO,PMS gui %lu byte tren RX=GPIO%d nhung khong co khung hop le\n", (unsigned long)got, s_pms_rx);
    }
    int t = s_pms_rx;
    s_pms_rx = s_pms_tx;
    s_pms_tx = t;
    uart_set_pin(PMS_UART, s_pms_tx, s_pms_rx, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE);
    uart_flush_input(PMS_UART);
    printf("INFO,Thu doi chan PMS: RX=GPIO%d TX=GPIO%d\n", s_pms_rx, s_pms_tx);
    *last_ok = now;
    *bytes_at_check = s_pms_bytes;
}

static void pms_task(void *arg)
{
    uint8_t f[32];
    int64_t last_ok = esp_timer_get_time();
    uint32_t bytes_at_check = 0;
    bool announced = false;
    (void)arg;
    for (;;) {
        pms_check_swap(&last_ok, &bytes_at_check);
        if (uart_read_bytes(PMS_UART, f, 1, pdMS_TO_TICKS(1000)) != 1) {
            continue;
        }
        s_pms_bytes++;
        if (f[0] != 0x42) {
            continue;
        }
        if (uart_read_bytes(PMS_UART, f + 1, 1, pdMS_TO_TICKS(100)) != 1 || f[1] != 0x4D) {
            continue;
        }
        if (uart_read_bytes(PMS_UART, f + 2, 30, pdMS_TO_TICKS(300)) != 30) {
            portENTER_CRITICAL(&s_pms_mux);
            s_pms.bad++;
            portEXIT_CRITICAL(&s_pms_mux);
            continue;
        }
        uint16_t len = (uint16_t)((f[2] << 8) | f[3]);
        uint16_t sum = 0;
        for (int i = 0; i < 30; i++) {
            sum = (uint16_t)(sum + f[i]);
        }
        uint16_t check = (uint16_t)((f[30] << 8) | f[31]);
        portENTER_CRITICAL(&s_pms_mux);
        if (len != 28 || sum != check) {
            s_pms.bad++;
        } else {
            s_pms.pm25_cf1 = (float)((f[6] << 8) | f[7]);
            s_pms.pm1 = (float)((f[10] << 8) | f[11]);
            s_pms.pm25 = (float)((f[12] << 8) | f[13]);
            s_pms.pm10 = (float)((f[14] << 8) | f[15]);
            s_pms.t_us = esp_timer_get_time();
            s_pms.frames++;
            last_ok = s_pms.t_us;
            bytes_at_check = s_pms_bytes;
        }
        portEXIT_CRITICAL(&s_pms_mux);
        if (last_ok == s_pms.t_us && !announced) {
            announced = true;
            printf("INFO,PMS OK tren RX=GPIO%d TX=GPIO%d\n", s_pms_rx, s_pms_tx);
        }
    }
}

static esp_err_t scd_cmd(uint16_t cmd)
{
    uint8_t b[2] = { (uint8_t)(cmd >> 8), (uint8_t)cmd };
    return i2c_master_transmit(s_scd_dev, b, 2, 100);
}

static bool scd_read_words(uint16_t cmd, uint16_t *out, int words)
{
    uint8_t buf[9];
    if (scd_cmd(cmd) != ESP_OK) {
        return false;
    }
    vTaskDelay(pdMS_TO_TICKS(2));
    if (i2c_master_receive(s_scd_dev, buf, (size_t)(words * 3), 100) != ESP_OK) {
        return false;
    }
    for (int i = 0; i < words; i++) {
        if (crc8(&buf[i * 3], 2) != buf[i * 3 + 2]) {
            s_scd.crc_bad++;
            return false;
        }
        out[i] = (uint16_t)((buf[i * 3] << 8) | buf[i * 3 + 1]);
    }
    return true;
}

static void scd_init(void)
{
    uint16_t serial[3];
    i2c_device_config_t dc = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7,
        .device_address = SCD41_ADDR,
        .scl_speed_hz = 100000,
    };
    if (i2c_master_probe(s_bus, SCD41_ADDR, 100) != ESP_OK) {
        printf("INFO,SCD41 khong tra loi o dia chi 0x62\n");
        return;
    }
    ESP_ERROR_CHECK(i2c_master_bus_add_device(s_bus, &dc, &s_scd_dev));
    scd_cmd(0x3F86);
    vTaskDelay(pdMS_TO_TICKS(600));
    if (scd_read_words(0x3682, serial, 3)) {
        printf("INFO,SCD41 serial %04X%04X%04X\n", serial[0], serial[1], serial[2]);
    }
    if (scd_cmd(0x21B1) == ESP_OK) {
        s_scd_found = true;
        s_scd.t_us = -SCD_MAX_AGE_US - 1;
        printf("INFO,SCD41 da bat do dinh ky 5 s\n");
    }
}

static void scd_poll(void)
{
    uint16_t w[3];
    if (!s_scd_found) {
        return;
    }
    if (!scd_read_words(0xE4B8, w, 1) || (w[0] & 0x07FF) == 0) {
        return;
    }
    if (scd_read_words(0xEC05, w, 3)) {
        s_scd.co2 = (float)w[0];
        s_scd.temp = -45.0f + 175.0f * (float)w[1] / 65535.0f;
        s_scd.rh = 100.0f * (float)w[2] / 65535.0f;
        s_scd.t_us = esp_timer_get_time();
    }
}

static void sht_init(void)
{
    uint8_t reset[2] = { 0x30, 0xA2 };
    i2c_device_config_t dc = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7,
        .scl_speed_hz = 100000,
    };
    if (i2c_master_probe(s_bus, SHT31_ADDR_A, 100) == ESP_OK) {
        s_sht_addr = SHT31_ADDR_A;
    } else if (i2c_master_probe(s_bus, SHT31_ADDR_B, 100) == ESP_OK) {
        s_sht_addr = SHT31_ADDR_B;
    } else {
        printf("INFO,SHT31 khong tra loi o 0x44/0x45\n");
        return;
    }
    dc.device_address = s_sht_addr;
    ESP_ERROR_CHECK(i2c_master_bus_add_device(s_bus, &dc, &s_sht_dev));
    i2c_master_transmit(s_sht_dev, reset, 2, 100);
    vTaskDelay(pdMS_TO_TICKS(20));
    s_sht_found = true;
    printf("INFO,SHT31 o dia chi 0x%02X\n", s_sht_addr);
}

static bool sht_read(float *t, float *rh)
{
    uint8_t cmd[2] = { 0x24, 0x00 };
    uint8_t b[6];
    if (!s_sht_found || i2c_master_transmit(s_sht_dev, cmd, 2, 100) != ESP_OK) {
        return false;
    }
    vTaskDelay(pdMS_TO_TICKS(20));
    if (i2c_master_receive(s_sht_dev, b, 6, 100) != ESP_OK) {
        return false;
    }
    if (crc8(b, 2) != b[2] || crc8(b + 3, 2) != b[5]) {
        return false;
    }
    *t = -45.0f + 175.0f * (float)((b[0] << 8) | b[1]) / 65535.0f;
    *rh = 100.0f * (float)((b[3] << 8) | b[4]) / 65535.0f;
    return true;
}

static void buzzer_set(bool on)
{
#if BUZZER_PWM_HZ > 0
    ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0, on ? 512U : 0U);
    ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0);
#else
    gpio_set_level(BUZZER_PIN, on ? BUZZER_ON_LEVEL : !BUZZER_ON_LEVEL);
#endif
}

static void buzzer_init(void)
{
#if BUZZER_PWM_HZ > 0
    ledc_timer_config_t t = {
        .speed_mode = LEDC_LOW_SPEED_MODE,
        .duty_resolution = LEDC_TIMER_10_BIT,
        .timer_num = LEDC_TIMER_0,
        .freq_hz = BUZZER_PWM_HZ,
        .clk_cfg = LEDC_AUTO_CLK,
    };
    ledc_channel_config_t c = {
        .gpio_num = BUZZER_PIN,
        .speed_mode = LEDC_LOW_SPEED_MODE,
        .channel = LEDC_CHANNEL_0,
        .timer_sel = LEDC_TIMER_0,
        .duty = 0,
        .hpoint = 0,
        .flags.output_invert = BUZZER_ON_LEVEL ? 0 : 1,
    };
    ESP_ERROR_CHECK(ledc_timer_config(&t));
    ESP_ERROR_CHECK(ledc_channel_config(&c));
#else
    gpio_config_t g = {
        .pin_bit_mask = 1ULL << BUZZER_PIN,
        .mode = GPIO_MODE_OUTPUT,
    };
    ESP_ERROR_CHECK(gpio_config(&g));
#endif
    buzzer_set(false);
}

static void buzzer_task(void *arg)
{
    (void)arg;
    buzzer_set(true);
    vTaskDelay(pdMS_TO_TICKS(120));
    buzzer_set(false);
    for (;;) {
        if (s_alarm == 1) {
            buzzer_set(true);
            vTaskDelay(pdMS_TO_TICKS(400));
            buzzer_set(false);
            vTaskDelay(pdMS_TO_TICKS(150));
        } else {
            buzzer_set(false);
            vTaskDelay(pdMS_TO_TICKS(50));
        }
    }
}

static void button_short(void)
{
    if (s_alarm == 1) {
        s_alarm = 2;
        s_armed = false;
        printf("INFO,Da tat coi. Bam SW2 lan nua de bat lai canh bao\n");
    } else if (!s_armed) {
        s_armed = true;
        s_alarm = s_over ? 1 : 0;
        printf("INFO,Da bat lai canh bao%s\n", s_over ? ", van vuot nguong nen coi keu ngay" : "");
    } else {
        s_armed = false;
        s_alarm = 2;
        printf("INFO,Da tat che do canh bao. Bam SW2 lan nua de bat lai\n");
    }
}

static void button_task(void *arg)
{
    int last = 1;
    int count = 0;
    int64_t pressed_at = 0;
    bool long_fired = false;
    (void)arg;
    for (;;) {
        int level = gpio_get_level(BTN_PIN);
        if (level != last) {
            if (++count >= 3) {
                last = level;
                count = 0;
                if (level == 0) {
                    pressed_at = esp_timer_get_time();
                    long_fired = false;
                } else if (!long_fired) {
                    button_short();
                }
            }
        } else {
            count = 0;
            if (last == 0 && !long_fired && esp_timer_get_time() - pressed_at >= (int64_t)BTN_LONG_MS * 1000LL) {
                long_fired = true;
                printf("MARK,%.1f\n", now_s());
                store_mark(now_s());
                s_mark = true;
            }
        }
        vTaskDelay(pdMS_TO_TICKS(20));
    }
}

static void alarm_update(bool pms_ok, const pms_data_t *p, bool scd_ok)
{
    static const char *const NAMES[3] = { "PM2.5", "PM10", "CO2" };
    int lv[3] = {
        pms_ok ? ui_level_pm25(p->pm25) : -1,
        pms_ok ? ui_level_pm10(p->pm10) : -1,
        scd_ok ? ui_level_co2(s_scd.co2) : -1,
    };
    int worst = -1;
    if (ALARM_CO2_PPM > 0.0f && scd_ok) {
        lv[2] = s_scd.co2 >= ALARM_CO2_PPM ? ALARM_LEVEL : 0;
    }
    for (int i = 0; i < 3; i++) {
        if (lv[i] >= ALARM_LEVEL && (worst < 0 || lv[i] > lv[worst])) {
            worst = i;
        }
    }
    s_over = worst >= 0;
    if (s_armed && s_alarm == 0 && s_over) {
        s_alarm = 1;
        printf("INFO,Canh bao %s vuot nguong, bat coi. Bam SW2 de tat\n", NAMES[worst]);
    }
}

static void hw_init(void)
{
    gpio_config_t led = {
        .pin_bit_mask = (1ULL << LED_R_PIN) | (1ULL << LED_G_PIN) | (1ULL << LED_B_PIN),
        .mode = GPIO_MODE_OUTPUT,
    };
    gpio_config_t btn = {
        .pin_bit_mask = 1ULL << BTN_PIN,
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE,
    };
    uart_config_t uc = {
        .baud_rate = 9600,
        .data_bits = UART_DATA_8_BITS,
        .parity = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
        .source_clk = UART_SCLK_DEFAULT,
    };
    i2c_master_bus_config_t bc = {
        .i2c_port = I2C_NUM_0,
        .sda_io_num = I2C_SDA_PIN,
        .scl_io_num = I2C_SCL_PIN,
        .clk_source = I2C_CLK_SRC_DEFAULT,
        .glitch_ignore_cnt = 7,
        .flags.enable_internal_pullup = true,
    };
    ESP_ERROR_CHECK(gpio_config(&led));
    ESP_ERROR_CHECK(gpio_config(&btn));
    led_set(0, 0, 1);
    ESP_ERROR_CHECK(uart_driver_install(PMS_UART, 512, 0, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_param_config(PMS_UART, &uc));
    ESP_ERROR_CHECK(uart_set_pin(PMS_UART, PMS_TX_PIN, PMS_RX_PIN, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE));
    ESP_ERROR_CHECK(i2c_new_master_bus(&bc, &s_bus));
}

static void nvs_init(void)
{
    esp_err_t e = nvs_flash_init();
    if (e == ESP_ERR_NVS_NO_FREE_PAGES || e == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        nvs_flash_erase();
        e = nvs_flash_init();
    }
    ESP_ERROR_CHECK(e);
}

static void boot_reset_check(void)
{
    if (gpio_get_level(BTN_PIN) != 0) {
        return;
    }
    printf("INFO,Dang giu SW2 luc khoi dong, giu tiep 3 s de xoa Wi-Fi da luu\n");
    for (int i = 0; i < 30; i++) {
        vTaskDelay(pdMS_TO_TICKS(100));
        if (gpio_get_level(BTN_PIN) != 0) {
            return;
        }
    }
    net_forget();
    for (int i = 0; i < 2; i++) {
        buzzer_set(true);
        vTaskDelay(pdMS_TO_TICKS(150));
        buzzer_set(false);
        vTaskDelay(pdMS_TO_TICKS(150));
    }
    while (gpio_get_level(BTN_PIN) == 0) {
        vTaskDelay(pdMS_TO_TICKS(50));
    }
}

void app_main(void)
{
    hw_init();
    printf("INFO,%s\n", FW_VERSION);
    if (ALARM_TEST) {
        printf("INFO,BAN THU: coi keu ngay khi CO2 >= %.0f ppm\n", (double)ALARM_CO2_PPM);
    }
    setenv("TZ", "ICT-7", 1);
    tzset();
    nvs_init();
    store_init();
    buzzer_init();
    boot_reset_check();
    net_init();
    web_start();
    scd_init();
    sht_init();
    s_lcd_ok = lcd_hw_init();
    xTaskCreate(buzzer_task, "buzzer", 2048, NULL, 3, NULL);
    xTaskCreate(pms_task, "pms", 3072, NULL, 5, NULL);
    xTaskCreate(button_task, "btn", 2048, NULL, 4, NULL);
    printf("HEADER,uptime_s,pm1,pm25,pm10,pm25_cf1,co2,temp_scd,rh_scd,temp_sht,rh_sht,pms_ok,scd_ok,sht_ok,pms_frames,pms_bad,scd_crc_bad\n");
    TickType_t wake = xTaskGetTickCount();
    int phase = 0;
    for (;;) {
        pms_data_t p;
        float ts = NAN;
        float hs = NAN;
        int64_t now = esp_timer_get_time();
        scd_poll();
        bool sht_ok = sht_read(&ts, &hs);
        portENTER_CRITICAL(&s_pms_mux);
        p = s_pms;
        portEXIT_CRITICAL(&s_pms_mux);
        bool pms_ok = p.frames > 0 && (now - p.t_us) < PMS_MAX_AGE_US;
        bool scd_ok = s_scd_found && (now - s_scd.t_us) < SCD_MAX_AGE_US;
        printf("DATA,%.1f,%.0f,%.0f,%.0f,%.0f,%.0f,%.2f,%.2f,%.2f,%.2f,%d,%d,%d,%lu,%lu,%lu\n",
               now_s(),
               pms_ok ? p.pm1 : NAN, pms_ok ? p.pm25 : NAN, pms_ok ? p.pm10 : NAN, pms_ok ? p.pm25_cf1 : NAN,
               scd_ok ? s_scd.co2 : NAN, scd_ok ? s_scd.temp : NAN, scd_ok ? s_scd.rh : NAN,
               ts, hs, pms_ok, scd_ok, sht_ok,
               (unsigned long)p.frames, (unsigned long)p.bad, (unsigned long)s_scd.crc_bad);
        store_sample_t smp = {
            .up = now_s(), .pms_ok = pms_ok, .scd_ok = scd_ok, .sht_ok = sht_ok,
            .pm1 = p.pm1, .pm25 = p.pm25, .pm10 = p.pm10,
            .co2 = s_scd.co2, .temp_scd = s_scd.temp, .rh_scd = s_scd.rh,
            .temp_sht = ts, .rh_sht = hs,
        };
        store_sample(&smp);
        alarm_update(pms_ok, &p, scd_ok);
        phase++;
        if (s_lcd_ok) {
            ui_data_t u = {
                .pm1 = p.pm1, .pm25 = p.pm25, .pm10 = p.pm10,
                .co2 = s_scd.co2,
                .temp = sht_ok ? ts : (scd_ok ? s_scd.temp : NAN),
                .rh = sht_ok ? hs : (scd_ok ? s_scd.rh : NAN),
                .pms_ok = pms_ok, .scd_ok = scd_ok, .sht_ok = sht_ok,
                .warmup = !pms_ok && now_s() < 30.0f,
                .mark = s_mark,
                .alarm = s_alarm,
                .uptime_s = (uint32_t)now_s(),
                .phase = phase,
            };
            net_lcd_text(phase / 2, u.net, sizeof u.net);
            s_mark = false;
            ui_draw(&u);
        }
        if (now_s() < 30.0f) {
            led_set(0, 0, 1);
        } else if (pms_ok && scd_ok && sht_ok) {
            led_set(0, 1, 0);
        } else {
            led_set(1, 0, 0);
        }
        vTaskDelayUntil(&wake, pdMS_TO_TICKS(PERIOD_MS));
    }
}
