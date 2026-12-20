idf_component_register(SRCS "main.c" "ui.c" "lcd_gfx.c" "lcd_esp.c" "store.c" "net.c" "web.c"
                            "ai/aq_forecast.c" "ai/aq_ae.c" "ai/aq_features.c"
                       INCLUDE_DIRS "."
                       EMBED_FILES "../../tools/app_lcd.html" "web/wifi.html" "web/chart.umd.min.js.gz"
                       PRIV_REQUIRES driver esp_timer esp_lcd esp_wifi esp_netif esp_event nvs_flash esp_http_server lwip)
