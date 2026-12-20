# Hướng dẫn lắp mạch và chạy AirGuard-E9 từ đầu

Tài liệu này dành cho người chưa có gì trong tay: mua linh kiện, nối dây, cài phần mềm, nạp firmware, chạy và kiểm tra đủ mọi chức năng. Làm lần lượt từ trên xuống. Mỗi bước đều có phần "kết quả đúng" để biết đã làm đúng chưa.

## 1. Chuẩn bị

- Máy tính chạy Ubuntu 22.04 trở lên (máy thật hoặc cài song song). Các script trong repo viết cho Linux.
- Điện thoại và máy tính dùng chung một mạng Wi-Fi.
- Cáp USB-C truyền được dữ liệu (cáp chỉ sạc sẽ không nhận mạch).
- Breadboard hoặc bo hàn, dây cắm đực-cái và đực-đực.

Máy Windows: cách đơn giản nhất là chạy Ubuntu từ USB boot hoặc cài song song. WSL dùng được nhưng phải chuyển cổng USB vào WSL bằng `usbipd`, phức tạp hơn nhiều.

## 2. Linh kiện

| Linh kiện | Số lượng | Ghi chú |
|---|---|---|
| ESP32-S3 DevKitC-1 N16R8 | 1 | flash 16 MB, PSRAM 8 MB, có 2 cổng USB-C |
| Cảm biến bụi PMS7003 (hoặc PMS5003) | 1 | kèm đế chuyển chân 1.27 mm sang 2.54 mm |
| Cảm biến CO₂ SCD41 (module) | 1 | loại module có sẵn điện trở kéo lên I2C |
| Cảm biến nhiệt ẩm SHT31 (module) | 1 | |
| Màn hình ST7789 1.47 inch 172x320 | 1 | loại có chân CS |
| LED RGB catot chung | 1 | loại anot chung cũng dùng được, xem mục 3 |
| Điện trở 220 Ω | 3 | cho LED |
| Nút nhấn 2 chân | 1 | SW2 |
| Còi (chủ động hoặc thụ động) | 1 | |
| Transistor NPN S8050 (hoặc 2N2222) | 1 | đóng ngắt còi |
| Điện trở 1 kΩ | 1 | vào chân base của transistor |
| Diode 1N4148 | 1 | chỉ cần khi dùng còi thụ động hoặc còi điện từ |

## 3. Nối dây

Rút cáp USB khỏi mạch trong lúc nối dây.

![Sơ đồ nối dây](docs/so_do_noi_day.png)

Nguồn: chân 5V của bo lấy từ cổng USB; chân 3V3 lấy từ ổn áp trên bo. GND của mọi linh kiện phải nối chung với GND của ESP32.

PMS7003 / PMS5003:

| Chân cảm biến | Nối vào |
|---|---|
| VCC | 5V |
| GND | GND |
| TX | GPIO17 |
| RX | GPIO18 |
| SET | để hở |
| RESET | để hở |

PMS phải dùng nguồn 5V (quạt bên trong cần 5V), nhưng chân tín hiệu là 3,3V nên nối thẳng vào ESP32 được. Nếu cắm nhầm TX và RX, firmware tự phát hiện và đổi lại sau 10 giây.

SCD41 và SHT31 (dùng chung bus I2C):

| Chân | SCD41 | SHT31 |
|---|---|---|
| Nguồn | VDD → 3V3 | VIN → 3V3 |
| GND | GND | GND |
| SDA | GPIO8 | GPIO8 |
| SCL | GPIO9 | GPIO9 |
| ADDR | không có | GND (hoặc để hở) |

Màn ST7789:

| Chân màn | Nối vào |
|---|---|
| VCC | 3V3 |
| GND | GND |
| CS | GPIO10 |
| SDA | GPIO11 |
| SCL | GPIO12 |
| DC | GPIO13 |
| RES | GPIO14 |
| BLK | GPIO21 |

LED RGB catot chung: chân R, G, B mỗi chân đi qua một điện trở 220 Ω rồi vào GPIO5, GPIO6, GPIO7; chân chung (chân dài nhất) nối GND. Nếu là LED anot chung: chân chung nối 3V3, và phải đổi `LED_ON` thành 0 trong firmware rồi build lại (mục 12). Nếu không đổi thì màu LED bị đảo, nhưng thiết bị vẫn chạy bình thường.

Nút SW2: một chân nối GPIO1, chân còn lại nối GND. Không cần điện trở ngoài, chip đã có điện trở kéo lên bên trong.

Còi qua transistor NPN:

| Chân | Nối vào |
|---|---|
| GPIO4 | điện trở 1 kΩ, đầu kia vào chân base (B) của transistor |
| Emitter (E) | GND |
| Collector (C) | chân âm (−) của còi |
| Chân dương (+) của còi | 5V |

Thứ tự chân E, B, C của S8050 và 2N2222 khác nhau tùy hãng, tra datasheet đúng mã đang có. Với còi thụ động hoặc còi điện từ, mắc thêm diode 1N4148 song song với còi: vạch của diode (catot) về phía chân dương của còi.

Trước khi cắm điện, kiểm tra lại ba điều:
1. Không có chân 5V nào chạm vào 3V3 hoặc GND.
2. SCD41, SHT31 và màn hình dùng 3V3, không dùng 5V.
3. Mọi GND đã nối chung.

## 4. Cài phần mềm

Mở Terminal (Ctrl + Alt + T) và chạy:

```bash
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip
sudo usermod -aG dialout $USER
```

Đăng xuất rồi đăng nhập lại Ubuntu một lần để quyền dùng cổng USB có hiệu lực. Kiểm tra bằng lệnh `groups`: phải thấy chữ `dialout`.

Tải code và cài thư viện:

```bash
cd ~
git clone -b nguoi3/kiem-tra-thiet-bi https://github.com/zhong1212/aq_monitor
cd aq_monitor
kiem_tra_thiet_bi/cai_dat.sh
```

Kết quả đúng: dòng cuối là `Cài xong. Bước tiếp: ...`. Bước này cần Internet và mất vài phút.

Nếu thấy dòng `Không cài được ai-edge-litert`, phần số đo và dự báo vẫn chạy, chỉ khung phát hiện bất thường bị tắt. Cách khắc phục được in ngay bên dưới dòng đó.

Từ đây trở đi, mọi lệnh đều chạy trong thư mục `~/aq_monitor`.

## 5. Nạp firmware

Cắm cáp USB vào cổng ghi "COM" hoặc "UART" trên bo, rồi chạy:

```bash
cd ~/aq_monitor
kiem_tra_thiet_bi/nap_firmware.sh
```

Script tự tìm cổng của mạch. Kết quả đúng: có dòng `Hash of data verified.` rồi `Xong.`.

Nếu báo `Không thấy mạch`:
- Thử cáp khác (cáp chỉ sạc không truyền dữ liệu) hoặc cắm sang cổng USB-C còn lại của bo.
- Chạy `ls /dev/ttyACM* /dev/ttyUSB*` để xem tên cổng, rồi chỉ định cổng: `PORT=/dev/ttyUSB0 kiem_tra_thiet_bi/nap_firmware.sh`.

Nếu báo `Failed to connect`: giữ nút BOOT trên bo, nhấn rồi thả nút RST, thả BOOT, rồi chạy lại.

## 6. Chạy

```bash
cd ~/aq_monitor
kiem_tra_thiet_bi/chay.sh
```

Kết quả đúng, terminal in lần lượt:

```
Đã nạp model dự báo LightGBM
Đã nạp autoencoder INT8 và RCA INT8, ngưỡng 0.2743
App: http://192.168.1.25:8080   (điện thoại phải cùng Wi-Fi với laptop)
INFO,sensor_check 1.8
INFO,SCD41 serial ...
INFO,SCD41 da bat do dinh ky 5 s
INFO,SHT31 o dia chi 0x44
INFO,LCD ST7789 172x320 san sang
INFO,PMS OK tren RX=GPIO17 TX=GPIO18
10:30:05 PM2.5   23 | CO2   650 | T 24.1 | RH 55 | OK
```

Mỗi 5 giây có một dòng số đo. Cuối dòng là `OK` nghĩa là cả 3 cảm biến đều chạy.

Dừng bằng Ctrl+C. Lần sau chỉ cần chạy lại `kiem_tra_thiet_bi/chay.sh`. Số đo được lưu ở `kiem_tra_thiet_bi/logs/trong_nha.csv`.

Mở web app:
- Trên máy tính: http://127.0.0.1:8080
- Trên điện thoại: gõ đúng địa chỉ `http://192.168.x.y:8080` mà terminal in ra. Có thể chọn "Thêm vào màn hình chính" để mở nhanh lần sau.

## 7. Kiểm tra từng chức năng

Làm lần lượt, đánh dấu từng mục khi đạt:

| Chức năng | Cách thử | Kết quả đúng |
|---|---|---|
| Còi lúc khởi động | nhấn RST trên bo | còi kêu "bíp" ngắn |
| LED | xem đèn sau khi khởi động | xanh dương 30 giây đầu, sau đó xanh lá |
| Màn hình | nhìn màn | 3 khung: Bụi mịn, CO₂, nhiệt độ và độ ẩm, chữ rõ, không lệch |
| SCD41 | hà hơi vào cảm biến 5 giây | CO₂ vọt lên vài nghìn ppm rồi giảm dần |
| SHT31 | áp tay gần cảm biến | nhiệt độ, độ ẩm tăng |
| PMS | đốt que hương cách 1 m rồi tắt | PM2.5 tăng rõ trong 1 phút |
| Nút SW2, nhấn giữ | nhấn giữ 1,5 giây | màn hình hiện DANH DAU, terminal in `ĐÃ ĐÁNH DẤU` |
| Nút SW2, nhấn nhanh | nhấn nhanh một lần, rồi nhấn lần nữa | lần đầu màn hình hiện TAT COI (khóa còi), lần sau mất chữ TAT COI (bật lại cảnh báo) |
| Web app | mở trên điện thoại | số đo giống màn LCD, cập nhật mỗi 2 giây |

Thử còi cảnh báo bằng bản thử. Bản này kêu ngay khi CO₂ từ 900 ppm trở lên. Dừng `chay.sh` (Ctrl+C) trước, rồi:

```bash
kiem_tra_thiet_bi/nap_firmware.sh thu
kiem_tra_thiet_bi/chay.sh
```

1. Hà hơi vào SCD41 cho CO₂ vượt 900 ppm. Còi kêu liên tục, màn hình hiện CANH BAO.
2. Nhấn SW2: còi tắt, màn hình hiện TAT COI.
3. Nhấn SW2 lần nữa: cảnh báo bật lại. Nếu CO₂ vẫn trên 900 thì còi kêu ngay.

Thử xong, nạp lại bản thường: `kiem_tra_thiet_bi/nap_firmware.sh`.

Ở bản thường, còi kêu khi PM2.5 trên 35,4 µg/m³, PM10 trên 154 µg/m³ hoặc CO₂ trên 1000 ppm.

Kiểm tra phần AI: để `chay.sh` chạy liên tục ít nhất 80 phút. Sau đó:
- Khung Dự báo trên app có số cho 30 và 60 phút tới.
- Khung Phát hiện bất thường hiện "Bình thường".
- Bấm vào hai khung này để xem biểu đồ lịch sử.
- Nấu ăn hoặc đốt hương gần máy, sau vài phút khung bất thường chuyển sang "BẤT THƯỜNG" và terminal in `*** AI: BẤT THƯỜNG ***`.

## 8. Để máy chạy lâu

`chay.sh` tự giữ cho máy tính không ngủ, kể cả khi gập màn hình. Cần cắm sạc cho máy tính. Nếu lỡ rút cáp, chương trình tự nối lại khi cắm lại.

Muốn ghi log riêng cho mỗi đợt đo, đặt tên ở sau lệnh, ví dụ `kiem_tra_thiet_bi/chay.sh ngoai_troi` sẽ ghi vào `kiem_tra_thiet_bi/logs/ngoai_troi.csv`.

So với trạm quan trắc và chấm model trên số đo thật: xem mục 9 và 10 trong README ở gốc repo.

## 9. Cập nhật khi nhóm sửa code

```bash
cd ~/aq_monitor
git pull
kiem_tra_thiet_bi/cai_dat.sh
kiem_tra_thiet_bi/nap_firmware.sh
```

## 10. Lỗi thường gặp

| Hiện tượng | Nguyên nhân và cách sửa |
|---|---|
| `Permission denied: '/dev/ttyACM0'` | chưa đăng xuất sau lệnh `usermod`; script sẽ hỏi mật khẩu sudo để mở quyền tạm |
| Cổng đang bận | còn chương trình khác mở cổng (Serial Monitor, Arduino IDE, `chay.sh` ở cửa sổ khác); tắt nó, hoặc `pkill -f app_bridge.py` |
| Cuối dòng `LỖI pms=0` | PMS không có nguồn 5V hoặc quạt không quay; chân SET bị nối GND; xem dòng `INFO,PMS ...` |
| `INFO,SCD41 khong tra loi` | dây SDA/SCL nhầm chỗ, SCD41 thiếu nguồn 3V3 |
| `INFO,SHT31 khong tra loi` | như trên; kiểm tra chân ADDR |
| Lúc được lúc lỗi `scd`/`sht` | bus I2C thiếu điện trở kéo lên: thêm 4,7 kΩ từ SDA lên 3V3 và từ SCL lên 3V3 |
| Màn hình trắng hoặc đen | kiểm tra dây CS, DC, RES, BLK; terminal có dòng `LCD ... san sang` không |
| Màn hình màu ngược, lệch hoặc lật | chỉnh `LCD_INVERT`, `LCD_X_GAP`, `LCD_MIRROR_X/Y` trong `sensor_check/main/lcd_esp.c` rồi build lại (mục 12) |
| LED sai màu | LED loại anot chung: đổi `LED_ON` thành 0 |
| Không có tiếng bíp khi khởi động | kiểm tra thứ tự chân E-B-C của transistor, điện trở 1 kΩ, nguồn 5V của còi |
| Điện thoại không mở được app | thử http://127.0.0.1:8080 trên máy tính trước; máy tính mở được mà điện thoại không thì chạy `sudo ufw allow 8080/tcp` và kiểm tra cùng Wi-Fi (không dùng Wi-Fi khách) |
| `Cổng 8080 đang bận` | cầu nối tự chuyển sang 8081; mở đúng địa chỉ terminal in ra |
| Khung AI báo chưa bật | cài thiếu `ai-edge-litert`, xem mục 4 |

## 11. Những gì chạy ở đâu

| Phần | Chạy trên |
|---|---|
| Đọc cảm biến, màn hình, LED, nút, còi | ESP32-S3 (firmware `sensor_check`) |
| Ghi log, dự báo LightGBM, autoencoder và RCA INT8, web app | máy tính (`app_bridge.py`), đọc mạch qua USB |
| Xem kết quả | trình duyệt trên điện thoại hoặc máy tính |

## 12. Tự build lại firmware

Chỉ cần khi đổi chân cắm, chỉnh màn hình, LED hay ngưỡng còi. Cài ESP-IDF 5.3.2 (một lần, khoảng 2 GB):

```bash
sudo apt install -y wget flex bison gperf cmake ninja-build ccache libffi-dev libssl-dev dfu-util libusb-1.0-0
mkdir -p ~/esp && cd ~/esp
git clone -b v5.3.2 --recursive https://github.com/espressif/esp-idf.git
cd esp-idf && ./install.sh esp32s3
```

Build và nạp:

```bash
. ~/esp/esp-idf/export.sh
cd ~/aq_monitor/kiem_tra_thiet_bi/sensor_check
idf.py set-target esp32s3
idf.py -p /dev/ttyACM0 build flash
```

Các hằng số hay chỉnh nằm ở đầu `main/main.c` (chân cắm, `LED_ON`, còi, `ALARM_LEVEL`, `ALARM_TEST`) và `main/lcd_esp.c` (màn hình). Bảng giải thích đầy đủ ở mục 11 của README.
