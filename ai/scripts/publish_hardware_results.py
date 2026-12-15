"""Summarize actual serial evidence. Does not alter ML acceptance decisions."""
import hashlib
import json
from pathlib import Path

R=Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def span(value):
    return str(value['min']) if value['min']==value['max'] else f"{value['min']}-{value['max']}"


def main():
    hw=json.loads((R/'reports/hardware/esp32s3_benchmark.json').read_text(encoding='utf-8'))
    fw=json.loads((R/'reports/firmware_build.json').read_text(encoding='utf-8'))
    rounding=json.loads((R/'reports/hardware/rounding_diagnosis.json').read_text(encoding='utf-8'))
    assert hw['hardware_measured'] and hw['all_golden_smoke_pass'] and hw['boots']==3
    assert len(hw['rows'])==6 and hw['clock_mhz']==[240]
    assert hw['firmware_file_sha256']==fw['binaries']['firmware.bin']['sha256']
    assert sha(R/'firmware/CMakeLists.txt')==hw['firmware_cmake_sha256']
    assert rounding['single_rounding']['max_FC_error_lsb']==0
    log=(R/'logs/esp_flash_COM5_reference_fc_softmax_single_rounding.log').read_text(encoding='utf-8',errors='replace')
    assert log.count('Hash of data verified.')==3
    backup=R/'firmware/device_pre_ai_COM5_20261215.bin'
    assert backup.stat().st_size==0x60000
    flash={'chip':'ESP32-S3 revision v0.2','port':'COM5','detected_flash_mb':16,'detected_embedded_psram_mb':8,
           'written_offsets':{'bootloader.bin':'0x0','partitions.bin':'0x8000','firmware.bin':'0x10000'},
           'write_hash_verified_files':3,'backup_path':str(backup.relative_to(R)),'backup_region':'0x0..0x5ffff inclusive; not a full 16MB dump',
           'backup_bytes':backup.stat().st_size,'backup_sha256':sha(backup),'firmware_file_sha256':hw['firmware_file_sha256'],
           'runtime_smoke_passed':True,'live_sensor_tested':False,'model_quality_approval_changed':False}
    (R/'reports/hardware/flash_session.json').write_text(json.dumps(flash,indent=2),encoding='utf-8')
    lines=['# AI_E9 - Đã nạp và đo trên ESP32-S3', '',
           '**Firmware kiểm tra AI đã nạp qua COM5 và chạy thành công trên ESP32-S3 thật. Hai model giữ nguyên trọng số.**','',
           '## Phần cứng và phương pháp','',
           '- Nhận diện thực tế: ESP32-S3 QFN56 revision v0.2, flash 16 MB, embedded PSRAM 8 MB. CPU ghi trong log: 240 MHz.',
           '- Sao lưu vùng flash 0x0..0x5ffff trước lần nạp đầu. Không erase toàn bộ flash, không ghi eFuse. Hash sau ghi của bootloader/partition/app đều được esptool xác nhận.',
           '- Ba lần reset bo. Mỗi lần/model: 20 golden vectors, 100 warm-up, 1.000 Invoke được đo. Có 3.000 lần đo/model; 20 vector là cùng tập lặp lại, không phải 60 vector độc lập.',
           '- Timing là aq_model_invoke INT8, gồm copy vào/ra và Invoke; không gồm load model, tính feature, đọc sensor, Wi-Fi/TLS/OLED.',
           '- PSRAM chưa bật trong firmware benchmark; PSRAM free=0 không phải bo thiếu PSRAM. Wi-Fi/TLS/OLED chưa bật.','',
           '## Kết quả trực tiếp trên chip','',
           '| Model | File byte | p50 µs | p95 µs | p99 µs | Arena dùng byte | Sai lệch golden tối đa LSB |',
           '|---|---:|---:|---:|---:|---:|---:|']
    for name,label in [('anomaly','Autoencoder INT8'),('rca','MLP RCA INT8')]:
        s=hw['summary'][name]
        lines.append(f"| {label} | {s['model_bytes']} | {span(s['p50_us'])} | {span(s['p95_us'])} | {span(s['p99_us'])} | {span(s['arena_used'])} | {span(s['smoke_max_lsb'])} |")
    lines += ['', 'Các khoảng trên là min-max của thống kê từng boot, không phải khoảng tin cậy. Mỗi boot, cả hai model đều smoke_pass=1 với giới hạn sai lệch tối đa 2 LSB; RCA không đổi argmax trên 20 vector.', '',
              '## RAM và phạm vi đo','',
              '- Hai model dùng **chung một arena tĩnh 65.536 byte**, nạp/chạy tuần tự. Arena-used là phần allocator sử dụng trong vùng đã dành; không được gọi arena-used là toàn bộ RAM của AI.',
              f"- Linker: RAM tĩnh {fw['linked_static_ram_bytes']:,} byte; flash {fw['linked_flash_bytes']:,} byte; firmware.bin {fw['binaries']['firmware.bin']['size_bytes']:,} byte.",
              f"- Heap nội thấp nhất ghi tại các checkpoint benchmark: {min(row['internal_min_free'] for row in hw['rows']):,} byte. Đây không phải đo peak toàn hệ thống dưới Wi-Fi/TLS/OLED/OTA.",
              '- Recorded DALTON replay trả err=0 cả ba lần; fixture PMS lỗi + CO2/nhiệt cao vẫn safety=1, ai_degraded=1. Đây là dữ liệu ghi sẵn và fixture chức năng, chưa phải cảm biến đang đo môi trường.','',
              '## Sai lệch số đã xử lý','',
              'Bản ESP-NN ban đầu: AE lệch tối đa 1 LSB, RCA 5 LSB, RCA không đạt giới hạn 2 LSB. Chỉ đổi Softmax rồi chỉ dùng reference FC/Softmax vẫn còn sai lệch. Không sửa golden hoặc hạ yêu cầu để coi là đạt.',
              'Đã tái hiện scalar requantization trên 20 RCA inputs: single-rounding khớp hoàn toàn mọi FC intermediate của TensorFlow BUILTIN_REF; double-rounding làm khác 5 đầu ra tầng (tối đa 1 LSB ở FC), sau Softmax thành sai lệch 5 LSB ở output.',
              'Cấu hình được giữ: TFLM reference FC/Softmax và TFLITE_SINGLE_ROUNDING=1 PUBLIC cho component cùng consumer. Trọng số/model/config active giữ nguyên. Kết quả runtime cuối cùng bên trên đã kiểm lại trên bo. Số đo này không được gắn nhãn là tốc độ FC/Softmax ESP-NN tối ưu.', '',
              '## Tệp bằng chứng và chạy lại','',
              '- `reports/hardware/esp32s3_benchmark.csv` và `.json`: sáu dòng benchmark, ba boot × hai model.',
              '- `reports/hardware/rounding_diagnosis.json`: kiểm số học trung gian; `flash_session.json`: hash/offset/backup.',
              '- Raw UART logs: '+', '.join('`'+path+'`' for path in hw['raw_logs'])+'.',
              '- `scripts/capture_esp_benchmark.py --port COM5 --runs 3`: reset và đo lại firmware đang nạp; script không ghi flash.',
              '- Firmware hiện tại nằm trong `firmware/release/`. Model vẫn ở `models/edge_candidate/`.', '',
              '## Trạng thái chất lượng giữ nguyên','',
              'Đã hoàn tất bước nạp/chạy/đo model thật. Chưa tích hợp sensor/OLED, Wi-Fi/TLS, LittleFS model slots hoặc OTA/rollback sản phẩm. Việc smoke test đạt chứng minh triển khai tính toán theo chuẩn kiểm, không chứng minh recall nguy hiểm, độ chính xác RCA hay mục tiêu 1/3/5 báo nhầm/ngày đã đạt. Các giới hạn chất lượng V3 tiếp tục áp dụng.', '',
              '## SHA-256','',f"Firmware: `{hw['firmware_file_sha256']}`",'']
    for name,digest in hw['model_sha256'].items():lines.append(f'{name}: `{digest}`')
    dest=R/'docs/AI_E9_Ket_qua_do_ESP32S3.md'
    dest.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(dest)


if __name__=='__main__':
    main()
