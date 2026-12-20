idf_component_register(SRCS "main.c" "ui.c" "lcd_gfx.c" "lcd_esp.c"
                       PRIV_REQUIRES driver esp_timer esp_lcd)
