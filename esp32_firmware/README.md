# AirGuard-E9: firmware ESP32-S3 (truyền tin và giám sát)

Toàn bộ hệ thống chạy trên một ESP32-S3 N16R8, không còn Raspberry Pi. Phần này gồm:
bus nội bộ `aq_bus`, web server (dashboard, REST, WebSocket) và cầu nối MQTT tùy chọn.
Mã C theo MISRA C:2012.

```
components/
  aq_core/   phần lõi C thuần, không gọi ESP-IDF -> kiểm thử được trên laptop
    aq_bus_core.c   pub/sub: cache 16 topic, phát cho sink, chống vòng lặp
    aq_api.c        logic /api/*, sink lưu lịch sử và sự kiện
    hist_ring.c     lịch sử 24 h (1440 phút) trong RAM
    aq_wsmsg.c      khung WebSocket {"topic","data"}, snapshot
    aq_json.c, aq_validate.c, aq_buf.c
  aq_net/    lớp ESP-IDF
    aq_bus.c        mutex FreeRTOS quanh aq_bus_core
    web_server.c    esp_http_server: trang nhúng flash, /api/*, /ws
    mqtt_link.c     esp-mqtt <-> aq_bus, Last Will aq/sys/airguard-e9
    wifi_sta.c      Wi-Fi (backoff 1 -> 30 s), SNTP, mDNS airguard.local
    web/            index.html, app.js, Chart.js (nhúng bằng EMBED_TXTFILES)
main/        app_main, lưu profile vào NVS, fake_sensor (demo)
host_test/   kiểm thử đơn vị phần lõi (gcc, ASan, UBSan)
host_demo/   aq_sim: chạy phần lõi + trang web trên laptop, kiểm thử tích hợp
tools/       misra_check.sh (cppcheck + addon misra)
```

## Chạy trên laptop

```sh
make -C host_test test                 # kiểm thử đơn vị
tools/misra_check.sh                   # MISRA C:2012 cho aq_core
make -C host_demo                      # build aq_sim ra /tmp/aq_host_build
/tmp/aq_host_build/aq_sim -s nau_an -m 127.0.0.1:1883   # mở http://127.0.0.1:8080
host_demo/integration_test.sh          # cần Mosquitto ở 127.0.0.1:1883
python3 host_demo/latency_ws.py 8080 100
```

`aq_sim` dùng đúng các file của `aq_core` và đúng trang web nhúng trong flash. Chỉ có lớp ESP-IDF
được thay bằng socket POSIX và libmosquitto. Dữ liệu cảm biến là giả lập.

## Build cho ESP32-S3

```sh
idf.py set-target esp32s3
idf.py menuconfig      # AirGuard-E9: Wi-Fi SSID/mật khẩu, MQTT URI (để trống = không dùng broker)
idf.py build flash monitor
```

## Trạng thái kiểm chứng

| Hạng mục | Kết quả |
|---|---|
| Kiểm thử đơn vị `aq_core` (ASan, UBSan, `-Wconversion -Werror`) | 117/117 đạt |
| MISRA C:2012, `aq_core` (cppcheck 2.19) | 0 vi phạm ngoài DEV-06, DEV-07 |
| Tích hợp aq_sim + Mosquitto thật | 16/16 đạt |
| POST profile → khung WS, loopback laptop | p50 0,23 ms, p95 1,29 ms (n = 100) |
| `idf.py build` (ESP-IDF v5.3.2, esp32s3), cả bản `CONFIG_AQ_FAKE_SENSOR=y` | 0 lỗi, 0 cảnh báo; app 1 120 208 B (27 % phân vùng 4 MB), DIRAM 35,7 % |
| MISRA cho lớp ESP-IDF | chưa quét: cppcheck báo syntaxError trên header ESP-IDF |
| Nạp board, đo Wi-Fi, heap, Last Will khi mất điện | **chưa làm** |

Các ngoại lệ MISRA đã duyệt nằm trong `tools/misra_suppressions.txt`:
- DEV-06 (8.7, 2.5): hàm tách file để kiểm thử.
- DEV-07 (11.5): `void *ctx` của callback.
