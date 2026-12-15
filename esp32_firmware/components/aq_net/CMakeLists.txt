idf_component_register(SRCS "src/aq_bus.c" "src/mqtt_link.c" "src/web_server.c" "src/wifi_sta.c"
                       INCLUDE_DIRS "include"
                       REQUIRES aq_core esp_http_server mqtt esp_wifi esp_netif esp_timer
                       PRIV_REQUIRES esp_event mdns
                       EMBED_TXTFILES "web/index.html" "web/app.js" "web/chart.umd.min.js")
