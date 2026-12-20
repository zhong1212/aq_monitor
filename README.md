# AirGuard-E9: máy đo chất lượng không khí

Nhánh `nguoi3/kiem-tra-thiet-bi` gom đủ những gì cần để chạy thiết bị thật trên ESP32-S3 và xem kết quả trên điện thoại:

- Firmware 2.0 chạy độc lập: đọc cảm biến PMS7003, SCD41, SHT31, hiện số lên màn ST7789, điều khiển LED và còi, tự phát Wi-Fi và web app, lưu lịch sử, chạy dự báo LightGBM và phát hiện bất thường (autoencoder INT8) ngay trên ESP32-S3. Chỉ cần cắm nguồn, không cần máy tính.
- Cầu nối chạy trên laptop (không bắt buộc): đọc mạch qua USB, ghi log CSV để kiểm tra độ chính xác cảm biến và chấm model.
- Code train và nén model AI (thư mục `ai/`, giữ nguyên từ nhánh `nguoi3/ai-ota`).
- Công cụ kiểm tra độ chính xác của cảm biến so với trạm quan trắc, và chấm model dự báo trên số đo thật.

Nhóm không dùng Raspberry Pi 5 nữa. Các phần chạy trên Pi (`web_service/`, `deploy/`, `tools/`) đã bỏ khỏi nhánh này.

![Web app](kiem_tra_thiet_bi/docs/app_tong_hop.png)

Người mới tự lắp mạch và chạy từ đầu: đọc [kiem_tra_thiet_bi/HUONG_DAN_LAP_RAP.md](kiem_tra_thiet_bi/HUONG_DAN_LAP_RAP.md) (linh kiện, sơ đồ nối dây, cài đặt, chạy, kiểm tra từng chức năng, lỗi thường gặp).

![Sơ đồ nối dây](kiem_tra_thiet_bi/docs/so_do_noi_day.png)

## Dùng nhanh

Nạp firmware một lần (cần máy tính, xem bên dưới). Sau đó chỉ cần cắm nguồn 5 V cho mạch (sạc điện thoại, cục dự phòng đều được):

1. Điện thoại vào Wi-Fi `AirGuard-E9`, mật khẩu `airguard9`.
2. Mở trình duyệt, vào `http://192.168.4.1`. Trang số liệu hiện ra, giống màn LCD, có dự báo và phát hiện bất thường.
3. Muốn xem bằng Wi-Fi nhà (không phải đổi mạng mỗi lần): vào `http://192.168.4.1/wifi`, chọn mạng nhà, nhập mật khẩu, bấm "Lưu và kết nối". Màn LCD sẽ hiện xen kẽ địa chỉ mới, ví dụ `192.168.1.23`. Chuyển điện thoại về Wi-Fi nhà rồi mở `http://192.168.1.23`.

Chi tiết ở mục 5.

Nạp firmware trên Ubuntu, cắm mạch vào cổng COM/UART rồi chạy:

```bash
git clone -b nguoi3/kiem-tra-thiet-bi https://github.com/zhong1212/aq_monitor
cd aq_monitor
kiem_tra_thiet_bi/cai_dat.sh
kiem_tra_thiet_bi/nap_firmware.sh
```

Xong là rút cáp, cắm nguồn ở đâu cũng chạy. Muốn ghi log CSV trên laptop (để so với trạm quan trắc, chấm model) thì để cáp cắm và chạy thêm `kiem_tra_thiet_bi/chay.sh`; lệnh này in ra địa chỉ `http://192.168.x.y:8080` của laptop, trang giống hệt trang trên mạch. Dừng bằng Ctrl+C.

| Script | Việc |
|---|---|
| `cai_dat.sh` | tạo môi trường Python `.venv` và cài thư viện theo `requirements.txt` (làm một lần) |
| `nap_firmware.sh` | tự tìm cổng và nạp firmware bản thường; `nap_firmware.sh thu` nạp bản thử còi; `nap_firmware.sh ai` nạp bản đo AI trên chip |
| `xem_cam_bien.sh` | (cắm cáp USB) mỗi 5 giây in cảm biến nào đang CHẠY, cảm biến nào TẮT, dùng để dò dây lỏng |
| `chay.sh` | (không bắt buộc) tự tìm cổng, chạy cầu nối, ghi log vào `kiem_tra_thiet_bi/logs/trong_nha.csv`; `chay.sh ngoai_troi` ghi vào file `ngoai_troi.csv` |

Mạch cắm ở cổng khác thì đặt cổng trước khi chạy, ví dụ `PORT=/dev/ttyUSB0 kiem_tra_thiet_bi/chay.sh`. Các mục bên dưới giải thích chi tiết từng bước nếu cần làm bằng tay.

## Tình trạng kiểm chứng

Đã chạy trên mạch thật (ESP32-S3 N16R8 của người 3, Ubuntu, Python 3.14):

- Nạp firmware bằng esptool, đọc được SCD41 và SHT31.
- PMS7003 đọc được sau khi xác định TX của cảm biến nối GPIO17 (firmware tự dò và báo `INFO,PMS OK`).
- Màn ST7789 172x320 hiện đúng bố cục.
- Cầu nối nạp được model LightGBM, autoencoder INT8 và RCA INT8 trên Python 3.14, ghi log liên tục.
- AI trên chip (autoencoder, RCA INT8): đã đo ngày 15/12 trên bo của nhóm, kết quả trùng từng bit với vector chuẩn (`ai/reports/hardware/`).

Đã chạy thử bằng dữ liệu giả lập, chưa xác nhận trên mạch:

- Firmware 2.0 (Wi-Fi, web app trên chip, dự báo và phát hiện bất thường trên chip). Đã build sạch bằng ESP-IDF 5.3.2. Phần dự báo, autoencoder và phần gom số theo phút được chạy trên máy tính bằng đúng code C của firmware: so với bản Python trên 48 giờ và 6 giờ dữ liệu giả lập (có một lần nấu ăn), số trung bình từng phút trùng khớp, dự báo lệch tối đa 0,6 (µg/m³ hoặc ppm, do làm tròn số đầu vào), tỉ số điểm bất thường lệch tối đa 0,02, số phút báo bất thường giống nhau (26 phút). Autoencoder C trùng từng bit với LiteRT trên 20 vector chuẩn và 3000 đầu vào ngẫu nhiên. Phần Wi-Fi và web server chưa chạy trên mạch thật.
- Còi GPIO4 và nút SW2 tắt/bật cảnh báo.
- Web app trên điện thoại với dự báo, phát hiện bất thường và hai màn lịch sử.
- So sánh với trạm quan trắc và chấm model dự báo trên số đo thật (cần đo đủ vài giờ đến vài ngày).

## Mục lục

1. Cấu trúc thư mục
2. Phần cứng và sơ đồ chân
3. Cài đặt trên Linux
4. Nạp firmware vào mạch
5. Chạy qua Wi-Fi, không cần máy tính
6. Sử dụng thiết bị: màn hình, LED, nút, còi
7. Web app trên điện thoại
8. Thử còi nhanh
9. Kiểm tra độ chính xác cảm biến
10. Kiểm tra phần AI
11. Tự build lại firmware
12. Lỗi thường gặp
13. Giới hạn hiện tại

## 1. Cấu trúc thư mục

```
kiem_tra_thiet_bi/
  HUONG_DAN_LAP_RAP.md     hướng dẫn lắp mạch và chạy từ đầu
  cai_dat.sh, nap_firmware.sh, chay.sh   cài đặt, nạp firmware, chạy (mục Dùng nhanh)
  xem_cam_bien.sh          xem cảm biến nào đang chạy hay tắt, qua cáp USB
  requirements.txt         thư viện Python kèm phiên bản đã chạy được
  requirements-ai.txt      thư viện chạy model INT8 (ai-edge-litert)
  sensor_check/            firmware ESP32-S3 (ESP-IDF 5.3)
    main/main.c            đọc cảm biến, nút, còi, cảnh báo
    main/ui.c              bố cục màn hình
    main/lcd_esp.c         giao tiếp ST7789
    main/net.c             Wi-Fi riêng AirGuard-E9, vào Wi-Fi nhà, lấy giờ
    main/web.c             web server: trang số liệu, trang cài Wi-Fi, API
    main/store.c           gom số theo phút, lịch sử, gọi model mỗi phút
    main/ai/               dự báo LightGBM và autoencoder INT8 viết bằng C
    main/web/              trang cài Wi-Fi, Chart.js nén gzip
    partitions.csv         bảng phân vùng flash (app 4 MB)
    tools/gen_*.py         sinh file C từ model, sinh font
    prebuilt/              file đã build sẵn để nạp ngay
  tools/
    app_bridge.py          cầu nối: USB -> log -> AI -> web app
    ai_engine.py           chạy autoencoder INT8 và RCA INT8 trên máy tính
    app_lcd.html           web app (dùng chung cho cầu nối và firmware)
    chart.umd.min.js       thư viện vẽ biểu đồ Chart.js 4.4.6 (MIT), chạy không cần Internet
    log_serial.py          chỉ ghi log (khi không cần app)
    report_sensors.py      đánh giá cảm biến, so với trạm quan trắc
    eval_forecast_device.py  chấm model dự báo trên số đo thật
  docs/                    ảnh minh họa dùng trong README
ai/                        code train, nén, model, firmware benchmark AI
common/                    tên topic MQTT dùng chung
docs/mqtt_contract.md      hợp đồng topic và payload
```

## 2. Phần cứng và sơ đồ chân

Bo mạch: ESP32-S3 N16R8 (flash 16 MB).

| Linh kiện | Chân ESP32-S3 | Ghi chú |
|---|---|---|
| PMS7003 / PMS5003, chân TX của cảm biến | GPIO17 | UART 9600, nguồn 5 V |
| PMS7003 / PMS5003, chân RX của cảm biến | GPIO18 | chân SET và RESET để hở |
| SCD41 | SDA GPIO8, SCL GPIO9 | I2C địa chỉ 0x62, nguồn 3,3 V |
| SHT31 | SDA GPIO8, SCL GPIO9 | chung bus với SCD41, địa chỉ 0x44 (hoặc 0x45) |
| ST7789 172x320 | CS 10, SDA 11, SCL 12, DC 13, RES 14, BLK 21 | đặt dọc |
| LED RGB | đỏ 5, xanh lá 6, xanh dương 7 | |
| Nút SW2 | GPIO1 | nhấn nối xuống GND, dùng điện trở kéo lên trong chip |
| Còi | GPIO4 | qua BJT NPN, xem bảng dưới |

Nối còi qua BJT NPN (ví dụ S8050, 2N2222):

| Chân | Nối với |
|---|---|
| GPIO4 | điện trở khoảng 1 kΩ, rồi vào base |
| Emitter | GND |
| Collector | chân âm của còi |
| Chân dương của còi | 5 V hoặc 3,3 V tùy loại còi |

GPIO4 phát xung 2,7 kHz nên còi chủ động hay thụ động đều kêu. Với còi thụ động nên mắc thêm một diode ngược song song với còi. GND của mọi linh kiện phải nối chung với GND của ESP32.

Nếu PMS không lên số, firmware tự đổi chéo chân TX/RX sau 10 giây và in ra dòng `INFO,PMS ...` cho biết kết quả.

## 3. Cài đặt trên Linux

Đã thử trên Ubuntu. Các lệnh dưới chạy trong terminal (kể cả terminal trong VS Code).

Gói hệ thống và quyền dùng cổng USB (làm một lần):

```bash
sudo apt update
sudo apt install -y git python3-venv python3-pip
sudo usermod -aG dialout $USER
```

Sau lệnh `usermod`, đăng xuất rồi đăng nhập lại Linux một lần. Gõ `groups` thấy chữ `dialout` là được.

Tải code và tạo môi trường Python:

```bash
git clone -b nguoi3/kiem-tra-thiet-bi https://github.com/zhong1212/aq_monitor
cd aq_monitor
python3 -m venv .venv
.venv/bin/pip install -r kiem_tra_thiet_bi/requirements.txt -r kiem_tra_thiet_bi/requirements-ai.txt
```

Từ đây trở đi, mọi lệnh đều chạy trong thư mục `aq_monitor`.

Nếu máy dùng Python quá mới (ví dụ 3.14) và `pip` báo không tìm thấy `onnxruntime` hoặc `ai-edge-litert`, cài Python 3.12 rồi tạo lại môi trường bằng `python3.12 -m venv .venv`.

Lần sau muốn cập nhật code mới nhất của nhánh:

```bash
git pull
```

## 4. Nạp firmware vào mạch

Cắm mạch vào cổng USB-C ghi "COM" hoặc "UART". Tìm tên cổng (chạy lệnh trước và sau khi cắm, cổng mới hiện ra là của mạch):

```bash
ls /dev/ttyACM* /dev/ttyUSB* 2>/dev/null
PORT=/dev/ttyACM0
```

Nạp (bản thường):

```bash
.venv/bin/python -m esptool --chip esp32s3 -p $PORT -b 460800 write-flash \
  0x0 kiem_tra_thiet_bi/sensor_check/prebuilt/bootloader.bin \
  0x8000 kiem_tra_thiet_bi/sensor_check/prebuilt/partition-table.bin \
  0x10000 kiem_tra_thiet_bi/sensor_check/prebuilt/sensor_check.bin
```

Thành công khi cuối màn hình có `Hash of data verified.`. Nếu báo không kết nối được: giữ nút BOOT, nhấn rồi thả RST, thả BOOT, chạy lại lệnh.

Nếu báo `Permission denied` mà chưa đăng xuất ở bước 3, chạy tạm `sudo chmod a+rw $PORT` (mất tác dụng khi rút cáp).

## 5. Chạy qua Wi-Fi, không cần máy tính

Nguồn: cắm cáp USB-C của bo vào cục sạc điện thoại 5 V (từ 1 A) hoặc sạc dự phòng. Bo tự hạ xuống 3,3 V cho SCD41, SHT31 và màn hình qua chân 3V3; PMS7003 và còi lấy 5 V từ chân 5V. Không cần nối gì với máy tính. Không cấp 5 V vào chân 3V3, không cấp nguồn ngoài vào chân 3V3 hay 5V khi đang cắm USB.

Firmware 2.0 tự làm mọi việc trên ESP32-S3: đọc cảm biến, gom số theo phút, lưu lịch sử (7 ngày nếu bo có PSRAM như N16R8, 24 giờ nếu không), chạy dự báo LightGBM và autoencoder mỗi phút, phát web app. Cắm nguồn 5 V vào cổng USB-C nào cũng được.

Mạch luôn phát Wi-Fi riêng:

| Mục | Giá trị |
|---|---|
| Tên Wi-Fi | `AirGuard-E9` |
| Mật khẩu | `airguard9` |
| Địa chỉ web app | `http://192.168.4.1` |
| Trang cài Wi-Fi | `http://192.168.4.1/wifi` |

Lần đầu điện thoại vào Wi-Fi `AirGuard-E9`, nhiều máy tự bật trang cài Wi-Fi. Nếu không thấy, mở trình duyệt và gõ địa chỉ ở bảng trên. Điện thoại có thể báo "Wi-Fi không có Internet", chọn vẫn giữ kết nối.

Cho mạch vào Wi-Fi nhà:

1. Vào `http://192.168.4.1/wifi`, đợi danh sách mạng hiện ra (bấm "Tìm lại" nếu trống).
2. Chọn mạng, nhập mật khẩu, bấm "Lưu và kết nối". Mạch chỉ dùng Wi-Fi 2.4 GHz.
3. Vài giây sau trang báo "Đã vào mạng ..." kèm địa chỉ, ví dụ `http://192.168.1.23`. Lúc mạch vào mạng nhà, Wi-Fi `AirGuard-E9` có thể đổi kênh làm điện thoại rớt mạng vài giây, đó là bình thường.
4. Chuyển điện thoại về Wi-Fi nhà, mở địa chỉ đó. Lần sau cắm điện mạch tự vào lại Wi-Fi nhà.

Địa chỉ trong mạng nhà hiện xen kẽ với chữ AirGuard-E9 ở dòng đầu màn LCD (đổi mỗi 5 giây). Khi chưa vào Wi-Fi nhà, dòng đó hiện xen kẽ `WiFi AirGuard-E9` và `192.168.4.1`.

Đổi sang mạng khác: vào lại trang `/wifi` (link "Cài Wi-Fi" ở cuối trang số liệu) và lưu mạng mới. Xóa Wi-Fi đã lưu: bấm "Quên Wi-Fi đã lưu", hoặc giữ SW2 trong lúc cắm điện (hoặc lúc nhấn RST) và giữ tiếp 3 giây, còi kêu 2 tiếng là đã xóa.

Giờ: khi vào Wi-Fi nhà có Internet, mạch tự lấy giờ chuẩn. Nếu chỉ dùng Wi-Fi `AirGuard-E9`, lần đầu mở trang trên điện thoại, mạch lấy giờ từ điện thoại. Dự báo cần biết giờ trong ngày nên chỉ bắt đầu sau khi có giờ.

Dự báo và phát hiện bất thường cần 80 phút đo liên tục sau khi cắm điện. Lịch sử nằm trong RAM nên mất khi rút điện.

### Ghi log trên laptop (không bắt buộc)

Mạch vẫn in số đo qua cổng USB như bản cũ, nên cầu nối trên laptop vẫn chạy được song song với Wi-Fi. Dùng khi cần file CSV để so với trạm quan trắc (mục 9) hoặc chấm model (mục 10).

```bash
systemd-inhibit --what=sleep:idle:handle-lid-switch .venv/bin/python kiem_tra_thiet_bi/tools/app_bridge.py \
  --port $PORT --ai-dir ai --out kiem_tra_thiet_bi/logs/trong_nha.csv
```

Khi chạy đúng, terminal in:

```
Đã nạp model dự báo LightGBM
Đã nạp autoencoder INT8 và RCA INT8, ngưỡng 0.2743
App: http://192.168.x.y:8080   (điện thoại phải cùng Wi-Fi với laptop)
INFO,airguard 2.0
10:30:05 PM2.5   23 | CO2   650 | T 24.1 | RH 55 | OK
```

- `systemd-inhibit` giữ cho laptop không ngủ, kể cả khi gập màn hình.
- Log được ghi tiếp vào cùng file mỗi lần chạy. Lịch sử 24 giờ gần nhất được nạp lại và tính lại dự báo, AI.
- Dừng bằng Ctrl+C. Mỗi lúc chỉ một chương trình được mở cổng, nên không chạy cùng `log_serial.py`.

Mở web app:

- Trên laptop: `http://127.0.0.1:8080`
- Trên điện thoại (cùng Wi-Fi): địa chỉ `http://192.168.x.y:8080` mà terminal in ra. Nếu dòng đó đã trôi mất, chạy `hostname -I` để xem IP của laptop.
- Muốn mở nhanh lần sau: menu trình duyệt, chọn "Thêm vào màn hình chính".

## 6. Sử dụng thiết bị: màn hình, LED, nút, còi

![Màn hình LCD](kiem_tra_thiet_bi/docs/lcd_canh_bao.png)

Màn hình ST7789 (cập nhật mỗi 5 giây) có 3 khung:

- Bụi mịn: PM1, PM2.5, PM10. Màu và tên cấp lấy theo cấp xấu hơn giữa PM2.5 và PM10 (thang US EPA 2024). PM1 chỉ để xem.
- CO₂: màu theo ngưỡng 800, 1000, 1500, 2000 ppm của nhóm.
- Nhiệt độ và độ ẩm, lấy từ SHT31 (SHT31 lỗi thì lấy từ SCD41).

Sáu cấp màu: Tốt (xanh lá), Trung bình (vàng), Kém (cam), Xấu (đỏ), Rất xấu (tím), Nguy hại (nâu đỏ).

Dòng tiêu đề hiện xen kẽ chữ AirGuard-E9 và địa chỉ web app (mục 5), mỗi 5 giây đổi một lần. Khi đang cảnh báo hoặc vừa đánh dấu thì chỉ hiện tiêu đề và ô bên phải.

Góc phải dòng tiêu đề chỉ hiện khi có việc:

| Ô | Nghĩa |
|---|---|
| CANH BAO (đỏ) | đang cảnh báo, còi đang kêu |
| TAT COI (xanh) | đã tắt còi, cảnh báo chưa hết |
| DANH DAU (xanh) | vừa nhấn SW2 để đánh dấu |
| Loi PMS / Loi SCD / Loi SHT (đỏ) | cảm biến không trả số |

LED RGB: xanh dương trong 30 giây đầu khởi động, xanh lá khi cả 3 cảm biến chạy, đỏ khi có cảm biến lỗi.

Còi:

- Khi khởi động còi kêu một tiếng ngắn, để biết dây còi nối đúng.
- Còi kêu ngay khi một lần đo (5 giây một lần) có PM2.5, PM10 hoặc CO₂ ở mức Kém trở lên: PM2.5 trên 35,4 µg/m³, PM10 trên 154 µg/m³, CO₂ trên 1000 ppm.
- Đã kêu thì kêu liên tục, kể cả khi số đo đã giảm, cho đến khi người dùng nhấn SW2.

Nút SW2:

| Đang ở trạng thái | Nhấn nhanh SW2 |
|---|---|
| Còi đang kêu (màn hình CANH BAO) | tắt còi, khóa cảnh báo (màn hình TAT COI) |
| Đã khóa cảnh báo (màn hình TAT COI) | bật lại cảnh báo; nếu lúc đó vẫn vượt ngưỡng thì còi kêu ngay |
| Bình thường, chưa kêu | khóa cảnh báo (màn hình TAT COI) |

Nhấn giữ SW2 1,5 giây là đánh dấu sự việc (nấu ăn, mở cửa, quét nhà...). Web app hiện chữ ĐÁNH DẤU; nếu đang chạy cầu nối thì giờ đánh dấu được ghi vào file `..._marks.csv` cạnh file log.

Giữ SW2 lúc cắm điện và giữ thêm 3 giây: xóa Wi-Fi đã lưu (còi kêu 2 tiếng).

## 7. Web app trên điện thoại

Trang chính giống màn LCD, cộng thêm hai khung AI:

- Dự báo: PM2.5 và CO₂ sau 30 và 60 phút (LightGBM), mỗi số tô màu theo cấp.
- Phát hiện bất thường: trạng thái Bình thường / Đang theo dõi / BẤT THƯỜNG, kèm thanh điểm so với ngưỡng.

Hai khung này cần 80 phút đo liên tục mới bắt đầu chạy. Trong lúc chờ, khung ghi còn bao nhiêu phút.

Bấm vào khung Dự báo để xem lịch sử, gồm hai biểu đồ:

1. Xu hướng và dự báo (cho người dùng): 3 giờ vừa đo nối với dự báo 1 giờ tới, nền tô màu theo cấp, có vạch "Bây giờ".
2. Đối chiếu dự báo với thực tế (cho giáo viên): các dự báo đã đưa ra trong quá khứ, vẽ vào đúng thời điểm mà chúng nhắm tới, đặt cạnh số đo thật. Nét đứt càng bám nét liền thì model đoán càng đúng. Sai số dạng số thì xem bằng lệnh ở mục 10.

![Lịch sử dự báo](kiem_tra_thiet_bi/docs/lich_su_du_bao.png)

Bấm vào khung Phát hiện bất thường để xem biểu đồ điểm bất thường theo thời gian, đường ngưỡng và các phút bị báo.

![Lịch sử bất thường](kiem_tra_thiet_bi/docs/lich_su_bat_thuong.png)

Màn lịch sử chỉ có biểu đồ, có thể chọn PM2.5 hoặc CO₂ và khoảng 3, 12 hoặc 24 giờ.

Góc phải trang hiện "Mất kết nối" khi điện thoại không còn nhận số từ mạch (rút điện, ra khỏi vùng Wi-Fi). Cuối trang có link "Cài Wi-Fi" khi trang được mở từ mạch.

## 8. Thử còi nhanh

Bản thử `sensor_check_thu.bin` kêu ngay khi CO₂ từ 900 ppm trở lên (PM2.5, PM10 giữ ngưỡng như bản thường). Dừng cầu nối (Ctrl+C) rồi nạp:

```bash
kiem_tra_thiet_bi/nap_firmware.sh thu
```

Nạp xong không cần cầu nối, cắm nguồn là thử được. Nếu chạy cầu nối (mục 5) thì terminal có dòng `INFO,BAN THU: coi keu ngay khi CO2 >= 900 ppm`. Hà hơi vào SCD41 vài giây, trong khoảng 5 giây còi kêu liên tục và màn hình hiện CANH BAO. Nhấn SW2 để tắt, nhấn lần nữa để bật lại cảnh báo.

Thử xong nạp lại bản thường (mục 4).

## 9. Kiểm tra độ chính xác cảm biến

Không có trạm chuẩn thì vẫn kiểm tra được mức hợp lý. Có trạm quan trắc gần nhà thì so được PM2.5.

Bước 1, đặt máy ngoài trời ít nhất 3 ngày: ban công hoặc bậu cửa sổ, che mưa và nắng nhưng gió lùa qua được, tránh xa bếp và cục nóng điều hòa. Ghi log bằng cầu nối với file riêng:

```bash
systemd-inhibit --what=sleep:idle:handle-lid-switch .venv/bin/python kiem_tra_thiet_bi/tools/app_bridge.py \
  --port $PORT --ai-dir ai --out kiem_tra_thiet_bi/logs/ngoai_troi.csv
```

Bước 2, chép PM2.5 theo giờ của trạm gần nhất vào `tram.csv` theo mẫu `kiem_tra_thiet_bi/tools/tram_mau.csv` (giờ Việt Nam):

```
time,pm25
2026-12-21 00:00,45.2
2026-12-21 01:00,48.0
```

File CSV tải từ AirNow (có cột `Date (LT)` và `Raw Conc.`) dùng được luôn. Nếu nguồn ghi giờ cuối khoảng đo, thêm `--station-hour end`.

Bước 3, chạy đánh giá:

```bash
.venv/bin/python kiem_tra_thiet_bi/tools/report_sensors.py kiem_tra_thiet_bi/logs/ngoai_troi.csv \
  --station tram.csv --out-dir kiem_tra_thiet_bi/reports/ngoai_troi
```

Kết quả nằm trong `bao_cao.json` và ảnh `so_sanh_tram_pm25.png`:

| Chỉ số | Ý nghĩa | Tốt khi |
|---|---|---|
| R2 | thiết bị lên xuống có khớp trạm không | gần 1 |
| do_doc | thiết bị đọc gấp bao nhiêu lần trạm | gần 1 |
| he_so_chan | độ lệch cố định (µg/m³) | gần 0 |
| MAE, RMSE | sai số (µg/m³) | nhỏ |
| muc_tieu_EPA_theo_ngay | ngưỡng US EPA cho cảm biến giá rẻ, tính trên trung bình ngày: R² ≥ 0,70; độ dốc 1 ± 0,35; hệ số chặn −5 đến +5; RMSE ≤ 7 (hoặc NRMSE ≤ 30%) | đạt cả 4 |

Báo cáo tách riêng giờ có độ ẩm trên 80%, vì cảm biến laser thường đọc cao khi trời ẩm. Báo cáo cũng in công thức hiệu chỉnh tuyến tính nếu cần.

CO₂ không có trạm để so: khi để ngoài trời có gió, `co2_phan_vi_2%` nên khoảng 420–480 ppm. SCD41 thường đọc ấm hơn SHT31 khoảng 1–3 °C vì tự tỏa nhiệt, như vậy là bình thường.

Theo datasheet: PMS7003 sai ±10 µg/m³ (0–100) và ±10% (100–500); SCD41 sai ±(50 ppm + 5%); SHT31 sai khoảng ±0,3 °C và ±2 %RH.

## 10. Kiểm tra phần AI

Kiểm tra phần mềm AI trên máy tính, không cần mạch:

```bash
cd ai
../.venv/bin/python cloud/team_forecast_worker.py --offline-replay data/replay/team_recorded_minute.jsonl --timezone Asia/Kolkata
../.venv/bin/python -m unittest discover -s tests -v
cd ..
```

Lệnh đầu in dự báo pm25 [40.6, 39.16], co2 [499.03, 500.77]. Lệnh sau phải đạt 10/10.

Chấm model dự báo trên số đo thật trong nhà (cần ít nhất khoảng 2,5 giờ đo liên tục, đo 1 ngày thì đáng tin hơn):

```bash
.venv/bin/python kiem_tra_thiet_bi/tools/report_sensors.py kiem_tra_thiet_bi/logs/trong_nha.csv \
  --out-dir kiem_tra_thiet_bi/reports/trong_nha
.venv/bin/python kiem_tra_thiet_bi/tools/eval_forecast_device.py kiem_tra_thiet_bi/reports/trong_nha/phut.jsonl \
  --ai-dir ai --out kiem_tra_thiet_bi/reports/trong_nha/du_bao.csv
```

Bảng kết quả so sai số LightGBM với cách đoán "giữ nguyên", đặt cạnh kết quả trên tập test DALTON. Cột "Cải thiện" dương nghĩa là model có ích trên số liệu nhà mình.

Đo AI chạy trên chip (autoencoder và RCA INT8). Bản này thay firmware cảm biến, đo xong phải nạp lại bản thường ở mục 4:

```bash
.venv/bin/python -m esptool --chip esp32s3 -p $PORT -b 460800 write-flash \
  0x0 ai/firmware/release/bootloader.bin 0x8000 ai/firmware/release/partitions.bin 0x10000 ai/firmware/release/firmware.bin
cd ai
../.venv/bin/python scripts/capture_esp_benchmark.py --port $PORT --runs 3
cd ..
```

Đạt khi cả 3 lần khởi động có `smoke_max_lsb=0`, `smoke_pass=1`, p95 khoảng 315 µs (autoencoder) và 75 µs (RCA), `POLICY_FIXTURE err=0`. Script ghi đè `ai/reports/hardware/`; chạy `git checkout -- ai/reports` để trả về bản gốc.

Phần train lại model xem `ai/README.md` và `ai/docs/chay_va_ghep_nhom.md`.

## 11. Tự build lại firmware

Chỉ cần khi sửa chân, sửa màn hình hay sửa logic còi. Cài ESP-IDF 5.3.2 (một lần):

```bash
sudo apt install -y wget flex bison gperf cmake ninja-build ccache libffi-dev libssl-dev dfu-util libusb-1.0-0
mkdir -p ~/esp && cd ~/esp
git clone -b v5.3.2 --recursive https://github.com/espressif/esp-idf.git
cd esp-idf && ./install.sh esp32s3
```

Build và nạp:

```bash
. ~/esp/esp-idf/export.sh
cd kiem_tra_thiet_bi/sensor_check
idf.py set-target esp32s3
idf.py -p $PORT build flash
```

Các hằng số hay chỉnh, đều nằm ở đầu file:

| File | Hằng số | Ý nghĩa |
|---|---|---|
| main/main.c | `PMS_RX_PIN`, `PMS_TX_PIN`, `I2C_SDA_PIN`, `I2C_SCL_PIN`, `BTN_PIN`, `LED_*_PIN` | chân cắm |
| main/main.c | `LED_ON` | đổi thành 0 nếu LED RGB loại anode chung |
| main/main.c | `BUZZER_PIN`, `BUZZER_ON_LEVEL`, `BUZZER_PWM_HZ` | còi; dùng BJT PNP thì `BUZZER_ON_LEVEL 0`; `BUZZER_PWM_HZ 0` để bật tắt thẳng |
| main/main.c | `ALARM_TEST` | 1 là bản thử còi (CO₂ từ 900 ppm) |
| main/main.c | `ALARM_LEVEL` | mức bắt đầu kêu: 2 là Kém, 3 là Xấu |
| main/main.c | `BTN_LONG_MS` | thời gian nhấn giữ SW2 để đánh dấu |
| main/lcd_esp.c | `LCD_INVERT`, `LCD_X_GAP`, `LCD_MIRROR_X`, `LCD_MIRROR_Y` | màu ngược, lệch ngang, lật hình |
| main/ui.c | `PM25_BOUNDS`, `PM10_BOUNDS`, `CO2_BOUNDS` | ngưỡng 6 cấp |
| main/net.h | `NET_AP_SSID`, `NET_AP_PASS` | tên và mật khẩu Wi-Fi riêng của mạch (mật khẩu ít nhất 8 ký tự) |

Web app trên mạch lấy đúng file `kiem_tra_thiet_bi/tools/app_lcd.html` lúc build, nên sửa trang ở đó thì cả cầu nối và mạch đều đổi. Trang cài Wi-Fi ở `main/web/wifi.html`.

Model AI trong firmware nằm ở `main/ai/`. Khi train lại model, sinh lại file C rồi build:

```bash
cd kiem_tra_thiet_bi/sensor_check
../../.venv/bin/python tools/gen_forecast_c.py ../../ai/models/cloud_selected main/ai/aq_forecast_model.h
../../.venv/bin/python tools/gen_ae_c.py ../../ai/models/edge_candidate main/ai/aq_ae_model.h
```

`gen_ae_c.py` cần `ai-edge-litert` (cài bằng `requirements-ai.txt`).

Font chữ màn hình được sinh từ DejaVu Sans Mono bằng `sensor_check/tools/gen_font.py`.

## 12. Lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| `Permission denied: '/dev/ttyACM0'` | đăng xuất rồi đăng nhập lại sau `usermod`, hoặc `sudo chmod a+rw $PORT` |
| Cổng đang bận | tắt Serial Monitor, PlatformIO, cầu nối hoặc chương trình khác đang mở cổng; trên Ubuntu có thể gỡ `modemmanager` |
| `Failed to connect to ESP32-S3` | giữ BOOT, nhấn rồi thả RST, thả BOOT, nạp lại |
| `pms=0` mãi | PMS cần nguồn 5 V, quạt phải quay; chân SET để hở; xem dòng `INFO,PMS ...` |
| `SCD41 khong tra loi` hoặc `SHT31 khong tra loi` | kiểm tra SDA/SCL, nguồn 3,3 V; thêm điện trở kéo lên 4,7 kΩ nếu bus chập chờn |
| Màn hình màu ngược, lệch, lật | chỉnh các hằng số trong `lcd_esp.c` rồi build lại |
| Không nghe tiếng bíp khi khởi động | kiểm tra dây còi và BJT; còi loại PNP thì đổi `BUZZER_ON_LEVEL` |
| Lỗi `the following arguments are required: --app-dir` | đang chạy `app_bridge.py` bản cũ; `git pull` lại |
| `Cổng 8080 đang bận` | còn một cầu nối khác đang chạy; cầu nối tự chuyển sang 8081, hoặc tắt bản cũ bằng `pkill -f app_bridge.py` |
| Điện thoại không mở được web app | mở `http://127.0.0.1:8080` trên laptop trước; laptop được mà điện thoại không thì `sudo ufw allow 8080/tcp` và kiểm tra cùng Wi-Fi (không dùng Wi-Fi khách) |
| Khung AI báo chưa bật model | (cầu nối) thiếu `ai-edge-litert` hoặc chưa thêm `--ai-dir ai` |
| Một cảm biến lúc chạy lúc tắt | chạy `kiem_tra_thiet_bi/xem_cam_bien.sh`, lay từng dây để tìm dây lỏng; cắm chắc rồi nhấn RST (SCD41, SHT31 chỉ được dò lúc khởi động) |
| Không thấy Wi-Fi `AirGuard-E9` | mạch chưa nạp firmware 2.0 (cổng USB in `INFO,airguard 2.0`), hoặc nguồn yếu: dùng cục sạc từ 1 A |
| Vào `AirGuard-E9` nhưng không mở được trang | tắt dữ liệu di động, gõ đúng `http://192.168.4.1` (không phải https) |
| Trang `/wifi` báo sai mật khẩu hoặc không thấy mạng | kiểm tra mật khẩu; mạng phải là 2.4 GHz; đặt mạch gần router |
| Mở địa chỉ mạng nhà không được | điện thoại phải ở cùng Wi-Fi nhà; Wi-Fi khách và một số mạng công ty chặn các máy nói chuyện với nhau |
| Dự báo mãi không có | cần 80 phút đo liên tục và cần có giờ: vào Wi-Fi có Internet, hoặc mở trang một lần từ điện thoại |

## 13. Giới hạn hiện tại

- Firmware 2.0 chưa chạy trên mạch thật (mới build và thử phần tính toán trên máy tính). Cần kiểm tra Wi-Fi, web app và AI trên bo.
- Lịch sử chỉ nằm trong RAM, mất khi rút điện. Web app dùng HTTP thường, ai vào được cùng Wi-Fi đều xem được số liệu.
- Mật khẩu Wi-Fi riêng của mạch cố định trong firmware (`airguard9`), đổi thì build lại.
- Trên chip chỉ chạy autoencoder, chưa chạy RCA (RCA không hiện trên app). Cầu nối trên laptop vẫn chạy RCA và ghi vào `..._ai.csv`.
- Model dự báo train trên dữ liệu DALTON (nhà ở Ấn Độ); cần chấm lại và train thêm bằng dữ liệu đo của nhóm.
- RCA chỉ hỗ trợ 3 nguyên nhân (nấu ăn, khói đốt, bụi thô) nên không hiện trên app; cầu nối vẫn ghi vào `..._ai.csv`.
- Autoencoder báo mọi thay đổi khác thường, kể cả lúc số đo tụt nhanh sau khi tắt bếp.
- Cảnh báo bằng còi dùng ngưỡng cố định, chưa đổi theo profile (trẻ em, hen suyễn...) như trên app demo của nhóm. Chế độ khóa cảnh báo không lưu qua lần khởi động lại.
