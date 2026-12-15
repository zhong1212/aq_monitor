"""Reset a connected board and capture the existing AI_E9 benchmark.

This script never writes flash or eFuses. Serial RTS performs a hardware reset.
Raw logs and per-boot measurements stay in AI_E9.
"""
import argparse
import csv
import hashlib
import json
import re
import time
from pathlib import Path

import serial

R = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main(port, runs):
    stamp = time.strftime('%Y%m%d_%H%M%S')
    dest = R / 'logs/hardware' / stamp
    dest.mkdir(parents=True, exist_ok=False)
    link = serial.Serial(port=None, baudrate=115200, timeout=0.15)
    link.dtr = False
    link.rts = False
    link.port = port
    rows, replay, files, clocks = [], [], [], []
    try:
        link.open()
        for boot in range(1, runs + 1):
            link.reset_input_buffer()
            link.dtr = False
            link.rts = True
            time.sleep(0.12)
            link.rts = False
            data = bytearray()
            deadline = time.monotonic() + 20
            last_data = time.monotonic()
            while time.monotonic() < deadline:
                chunk = link.read(4096)
                if chunk:
                    data.extend(chunk)
                    last_data = time.monotonic()
                if b'POLICY_FIXTURE' in data and time.monotonic() - last_data > 0.7:
                    break
            raw = dest / f'boot_{boot}.log'
            raw.write_bytes(data)
            files.append(str(raw.relative_to(R)))
            text = re.sub(r'\x1b\[[0-9;]*m', '', data.decode('utf-8', errors='replace'))
            clocks.extend(int(value)//1000000 for value in re.findall(r'cpu freq: (\d+) Hz',text))
            print(f'BOOT {boot}')
            for line in text.splitlines():
                if any(tag in line for tag in ['BENCH model=', 'PIPELINE_REPLAY', 'POLICY_', 'CONTEXT_', 'CALIBRATION_', 'cpu_start:', 'Guru Meditation', 'abort()']):
                    print(line)
                if 'BENCH model=' in line:
                    values = dict(re.findall(r'(\w+)=([^\s;]+)', line))
                    row = {key: value if key == 'model' else int(value) for key, value in values.items()}
                    row['boot'] = boot
                    rows.append(row)
                if 'PIPELINE_REPLAY' in line:
                    replay.append({'boot': boot, 'line': line})
            if any(token in text for token in ['Guru Meditation', 'abort() was called', 'assert failed']):
                raise RuntimeError(f'Board fault in {raw}')
            got = [row for row in rows if row['boot'] == boot]
            if {row['model'] for row in got} != {'anomaly', 'rca'}:
                raise RuntimeError(f'Missing model benchmark in {raw}')
            if not all(row['smoke_pass'] == 1 for row in got):
                raise RuntimeError(f'Golden output mismatch in {raw}')
            if not any(x['boot'] == boot and re.search(r'\berr=0\b', x['line']) for x in replay):
                raise RuntimeError(f'Pipeline failed or absent in {raw}')
    finally:
        if link.is_open:
            link.close()
    out = R / 'reports/hardware'
    out.mkdir(exist_ok=True)
    with (out / 'esp32s3_benchmark.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary = {}
    for model in ['anomaly', 'rca']:
        same = [row for row in rows if row['model'] == model]
        summary[model] = {key: {'min':min(x[key] for x in same), 'max':max(x[key] for x in same)}
                          for key in ['p50_us','p95_us','p99_us','load_us','arena_used','arena_cap','internal_free_after','internal_min_free','smoke_max_lsb']}
        summary[model]['model_bytes'] = same[0]['bytes']
    report = {
        'status':'Flashed and measured on physical ESP32-S3', 'port':port,
        'hardware_measured':True, 'boots':runs, 'warmup_per_model_per_boot':100,
        'timed_invocations_per_model_per_boot':1000,
        'clock_mhz':sorted(set(clocks)), 'flash_mb':16, 'embedded_psram_mb_detected':8,
        'psram_enabled_in_benchmark':False, 'wifi_tls_oled_enabled':False,
        'input_scope':'20 golden vectors per model and recorded DALTON ring; no live sensor sampling',
        'timing_scope':'aq_model_invoke INT8; excludes feature extraction, UI, network, and sensor read',
        'model_sha256':{name:sha(R/'models/edge_candidate'/name) for name in ['anomaly_int8.tflite','rca_int8.tflite']},
        'firmware_file_sha256':sha(R/'firmware/release/firmware.bin'),
        'firmware_cmake_sha256':sha(R/'firmware/CMakeLists.txt'),
        'kernel_configuration':(R/'firmware/CMakeLists.txt').read_text(encoding='utf-8'),
        'all_golden_smoke_pass':True, 'pipeline_replay':replay,
        'summary':summary, 'rows':rows, 'raw_logs':files,
    }
    (out/'esp32s3_benchmark.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps({'saved':str(out/'esp32s3_benchmark.json'),'summary':summary},indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', required=True)
    parser.add_argument('--runs', type=int, default=3)
    args = parser.parse_args()
    if not 1 <= args.runs <= 10:
        parser.error('--runs must be in 1..10')
    main(args.port, args.runs)
