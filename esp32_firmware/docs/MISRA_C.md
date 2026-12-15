# MISRA C:2012 cho firmware AirGuard-E9 (ESP32-S3)

Toàn bộ mã C **được nạp vào chip** viết theo MISRA C:2012, chỉ dùng thư viện chuẩn C11 cùng API của
ESP-IDF, và được kiểm tra bằng một công cụ, một cấu hình.

## 1. Phạm vi

| Thuộc phạm vi (quét mỗi lần) | Ngoài phạm vi (ghi rõ lý do) |
|---|---|
| `components/aq_core/` – lõi C thuần: bus, API, lịch sử, JSON, kiểm tra dữ liệu, định dạng | `managed_components/`, ESP-IDF – mã của Espressif, không sửa |
| `components/aq_net/` – Wi-Fi, MQTT, HTTP/WebSocket, log, đồng hồ | `host_test/` – kiểm thử đơn vị chạy trên laptop |
| `main/` – `main.c`, `fake_sensor.c` (bộ phát dữ liệu demo) | `host_demo/` – trình giả lập trên laptop (POSIX, libmosquitto) |
| | `web_assets.c` – CMake sinh từ `web/` lúc build (1,3 MB mảng byte hằng `static const uint8_t` + 3 struct); không quét, mẫu sinh nằm trong `web_assets.cmake` |
| | `web/*.js`, `web/*.html` – chạy trên trình duyệt, không phải C |

## 2. Cách kiểm tra

```bash
. ~/esp/esp-idf/export.sh
idf.py -B /tmp/aq_idf_build build          # sinh compile_commands.json (include + macro thật)
tools/misra_check.sh /tmp/aq_idf_build     # cppcheck 2.19 + addon misra
make -C host_test test                     # kiểm thử đơn vị aq_core, ASan + UBSan
```

`misra_check.sh` quét `aq_core` độc lập. Sau đó nó quét `aq_net` và `main` với đúng cờ biên dịch của
ESP-IDF. Script chỉ báo **đạt** khi không còn vi phạm nào ngoài sổ ngoại lệ ở mục 4.
Ghi chú công cụ: cppcheck 2.19 bỏ qua chú thích `cppcheck-suppress` khi đường dẫn có ký tự không phải ASCII
(ví dụ thư mục `HUST- NHÚNG`). Script vì vậy quét qua một symlink có tên ASCII.
Muốn kiểm tra rằng bộ quét không che lỗi, chạy lại cppcheck **không** bật `--inline-suppr`: cppcheck phải
báo đúng 15 cảnh báo tại 13 dòng có ghi DEV (cùng một cảnh báo phong cách `constParameterCallback`).

## 3. Quy tắc viết code thống nhất

| Quy tắc | Rule | Cách làm |
|---|---|---|
| Kiểu kích thước cố định | Dir 4.6 | `uint32_t`, `int32_t`, `size_t`, `uint8_t` |
| Không cấp phát động | 21.3 | Bộ đệm tĩnh: slot WS, bộ đệm trả lời (PSRAM), mutex tĩnh `xSemaphoreCreateMutexStatic` |
| Không `<stdio.h>` | 21.6 | Ghép JSON bằng `aq_buf_*`; số thập phân bằng `aq_buf_fixed` (số nguyên ×10ⁿ, không `double`) |
| Không `<time.h>` | 21.10 | Giờ hệ thống qua `aq_clock_now_s()` (gettimeofday của newlib); ISO 8601 `+07:00` bằng `aq_buf_iso_vn` (thuật toán ngày dân sự, số nguyên) |
| Không `atoi`/`atof` | 21.7 | `aqv_parse_u32()` kiểm tra chữ số, tràn số, khoảng giá trị |
| Không mở rộng ngôn ngữ | 1.2 | Không `asm`: trang web nhúng bằng mảng C sinh lúc build (`web_assets.cmake`), không dùng `EMBED_TXTFILES` |
| Không `_Generic` | 1.4 | Gọi thẳng `esp_mqtt_client_subscribe_single` thay vì macro `esp_mqtt_client_subscribe` |
| Một điểm thoát | 15.5 | Biến `rc`/`ok` và một `return` cuối hàm; không `break`/`continue` |
| Luôn `{}`; chuỗi `else if` kết thúc bằng `else {}` | 15.6, 15.7 | Kể cả `if` một dòng |
| Dùng giá trị trả về | 17.7 | Kiểm tra, hoặc `(void)` khi cố ý bỏ qua (`memcpy`, `xTaskNotifyGive`, …) |
| Hằng không dấu có hậu tố `U` | 7.2 | `0U`, `5000U`; spinlock khởi tạo bằng `portMUX_INITIALIZE()` thay cho hằng không hậu tố |
| Đối tượng chỉ dùng trong một hàm thì khai báo trong hàm | 8.9 | `static` cục bộ (mutex buffer, slot WS, lịch sử 24 h) |
| Tên `static` không trùng giữa các file | 5.9 | Tiền tố theo module: `s_web_mux`, `s_main_mux`, `s_mqtt_up` |
| Mảng `extern` phải có kích thước | 8.11 | Trang web xuất dưới dạng `aq_web_asset_t {data, len}` |
| Không ép kiểu biểu thức phức hợp | 10.8 | Tính vào biến trung gian cùng kiểu rồi mới ép |
| Có khai báo trước định nghĩa | 8.4 | `void app_main(void);` trước định nghĩa |

## 4. Sổ ngoại lệ (deviation)

Mỗi ngoại lệ có mã DEV. Mã đó được ghi ngay tại dòng code bằng chú thích `cppcheck-suppress … ; DEV-xx`,
hoặc ghi theo file trong `tools/misra_suppressions.txt`.

| Mã | Rule | Vị trí | Lý do | Giảm rủi ro |
|---|---|---|---|---|
| DEV-06 | 8.7, 2.5 (Advisory) | `aq_core/src/*.c`, `aq_core/include/*.h` | Lõi tách riêng để kiểm thử trên laptop; khi quét `aq_core` riêng, cppcheck không thấy chỗ dùng ở `aq_net`/`host_test` | Mỗi module có header riêng; 130 phép kiểm tra trong `host_test` |
| DEV-07 | 11.5 (Advisory) | `aq_api.c` (sink bus), `web_server.c` (`httpd_queue_work`), `mqtt_link.c` (`esp_event`) | API callback của C/ESP-IDF truyền dữ liệu qua `void *` | Ép về đúng một kiểu đã đăng ký, ngay đầu hàm |
| DEV-08 | 10.4 | `aq_net/src/aq_log.c` (5 dòng) | Macro `ESP_LOGx` của ESP-IDF so sánh mức log (enum) với hằng `int` bên trong macro | Macro log chỉ xuất hiện ở file này; phần còn lại gọi `aq_log_*`, có số đối số cố định |
| DEV-09 | 10.1, 10.4, 12.2 | `HTTPD_DEFAULT_CONFIG()` (`web_server.c`), `WIFI_INIT_CONFIG_DEFAULT()` (`wifi_sta.c`) | Macro cấu hình mặc định của ESP-IDF có hằng không hậu tố và phép dịch bit trong macro | Chỉ dùng để khởi tạo; các trường cần đổi được gán lại bằng hằng có kiểu rõ |
| DEV-10 | 19.2 (Advisory) | `wifi_sta.c`: `wifi_config_t` | Kiểu `union` do API `esp_wifi_set_config` quy định | Xóa toàn bộ bằng `memset`; chỉ ghi nhánh `.sta` |
| DEV-11 | 8.7 (Advisory) | `app_main` (`main.c`), `fake_sensor_start` (`fake_sensor.c`) | `app_main` là điểm vào do ESP-IDF gọi; `fake_sensor_start` chỉ được gọi khi `CONFIG_AQ_FAKE_SENSOR=y` | Khai báo trong header/có prototype; cả hai cấu hình đều được build và quét |

Ngoài ra, `on_event` trong `mqtt_link.c` có chú thích bỏ qua cảnh báo `constParameterCallback`. Đây là cảnh
báo phong cách của cppcheck, không phải một rule MISRA. Chữ ký hàm do `esp_event` quy định.

## 5. Kết quả hiện tại

| Hạng mục | Kết quả |
|---|---|
| `idf.py build` (ESP-IDF v5.3.2, esp32s3), bản mặc định | 0 lỗi, 0 cảnh báo; app 1 218 144 B (29 % phân vùng 4 MB) |
| `idf.py build`, bản `CONFIG_AQ_FAKE_SENSOR=y` + có URI MQTT | 0 lỗi, 0 cảnh báo |
| `tools/misra_check.sh` cho cả hai cấu hình (cppcheck 2.19, 15 file `.c`) | 0 vi phạm ngoài DEV-06…DEV-11 |
| `host_test` (gcc `-Wconversion -Werror`, ASan + UBSan) | 130/130 phép kiểm tra đạt |
| `host_demo/integration_test.sh` (Mosquitto, laptop) | 16/16 tình huống đạt |

Giới hạn: cppcheck chỉ kiểm tra được một phần các rule MISRA (chủ yếu là các rule có thể quyết định bằng
phân tích tĩnh). Kết quả trên **không** tương đương chứng nhận MISRA bằng công cụ thương mại như PC-lint
hay Polyspace. Firmware cũng **chưa** được nạp và chạy trên board thật.
