# Trang web -> mang C (web_assets.c) luc build, khong dung EMBED_TXTFILES/asm (MISRA 1.2).
set(WEB_DIR "${CMAKE_CURRENT_LIST_DIR}/web")
set(WEB_C "${CMAKE_CURRENT_BINARY_DIR}/web_assets.c")

idf_component_register(SRCS "src/aq_bus.c" "src/aq_clock.c" "src/aq_log.c" "src/mqtt_link.c" "src/web_server.c" "src/wifi_sta.c" "${WEB_C}"
                       INCLUDE_DIRS "include"
                       REQUIRES aq_core esp_http_server mqtt esp_wifi esp_netif esp_timer
                       PRIV_REQUIRES esp_event mdns)

# ESP-IDF doc file nay o che do script de lay phu thuoc: chi tao lenh sinh file khi build that.
if(NOT CMAKE_BUILD_EARLY_EXPANSION)
    add_custom_command(OUTPUT "${WEB_C}"
        COMMAND ${CMAKE_COMMAND} -DOUT=${WEB_C} -DWEB=${WEB_DIR} -P "${CMAKE_CURRENT_LIST_DIR}/web_assets.cmake"
        DEPENDS "${WEB_DIR}/index.html" "${WEB_DIR}/app.js" "${WEB_DIR}/chart.umd.min.js"
                "${CMAKE_CURRENT_LIST_DIR}/web_assets.cmake"
        VERBATIM)
endif()
