idf_component_register(SRCS "main.c" "fake_sensor.c"
                       INCLUDE_DIRS "."
                       REQUIRES aq_core aq_net nvs_flash app_update esp_timer)
