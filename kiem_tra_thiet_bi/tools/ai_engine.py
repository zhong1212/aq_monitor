import json
import os
import sys

import numpy as np
import pandas as pd

V = ["pm1", "pm25", "pm10", "co2", "temp", "rh"]
CAUSES = ["nau_an", "khoi_dot", "dong_nguoi", "bui_tho", "ngoai_troi", "loi_cam_bien", "khong_ro"]
CAUSE_VI = {
    "nau_an": "Nấu ăn / chiên rán",
    "khoi_dot": "Khói, đốt hương / nến",
    "dong_nguoi": "Đông người / thiếu thông gió",
    "bui_tho": "Bụi thô, quét dọn",
    "ngoai_troi": "Ô nhiễm từ ngoài trời",
    "loi_cam_bien": "Lỗi cảm biến",
    "khong_ro": "Không rõ",
}
MIN_CAUSE_CONFIDENCE = 0.6
DEBOUNCE = 3


def load_interpreter(path):
    try:
        from ai_edge_litert.interpreter import Interpreter
    except ImportError:
        from tensorflow.lite import Interpreter
    it = Interpreter(model_path=path, num_threads=1)
    it.allocate_tensors()
    return it


class Int8Model:
    def __init__(self, path):
        self.it = load_interpreter(path)
        self.inp = self.it.get_input_details()[0]
        self.out = self.it.get_output_details()[0]
        self.in_s, self.in_z = self.inp["quantization"]
        self.out_s, self.out_z = self.out["quantization"]

    def run(self, x):
        q = np.clip(np.round(x / self.in_s) + self.in_z, -128, 127).astype(np.int8)[None]
        self.it.set_tensor(self.inp["index"], q)
        self.it.invoke()
        y = self.it.get_tensor(self.out["index"])[0].astype(np.float32)
        return (y - self.out_z) * self.out_s


def ae_features(df, scales):
    z = df[V].to_numpy("float32").copy()
    z[:, :3] = np.log1p(np.maximum(z[:, :3], 0))
    base = pd.DataFrame(z).rolling(60).median().shift(10).to_numpy("float32")
    dev = np.clip((z - base) / scales, -8, 8)
    return dev[-10:].reshape(-1)


def evidence_text(f):
    out = []
    if np.isfinite(f["pm25_factor"]) and f["pm25_factor"] >= 1.3:
        out.append(f"PM2.5 gấp {f['pm25_factor']:.1f} lần mức nền 45 phút trước")
    if np.isfinite(f["pm25_diff15"]) and abs(f["pm25_diff15"]) >= 5:
        out.append(f"PM2.5 {'tăng' if f['pm25_diff15'] > 0 else 'giảm'} {abs(f['pm25_diff15']):.0f} µg/m³ trong 15 phút")
    if np.isfinite(f["co2_slope"]) and abs(f["co2_slope"]) >= 3:
        out.append(f"CO₂ {'tăng' if f['co2_slope'] > 0 else 'giảm'} {abs(f['co2_slope']):.0f} ppm/phút")
    if np.isfinite(f["temp_d15"]) and abs(f["temp_d15"]) >= 0.5:
        out.append(f"Nhiệt độ {f['temp_d15']:+.1f} °C so với 15 phút trước")
    if np.isfinite(f["rh_d15"]) and abs(f["rh_d15"]) >= 3:
        out.append(f"Độ ẩm {f['rh_d15']:+.0f} % so với 15 phút trước")
    if np.isfinite(f["ratio_25_10"]):
        out.append(f"Tỉ lệ PM2.5/PM10 = {f['ratio_25_10']:.2f}")
    return out


class EdgeAI:
    def __init__(self, ai_dir):
        root = os.path.abspath(ai_dir)
        sys.path.insert(0, os.path.join(root, "scripts"))
        from prepare_experiment import rca
        self.rca_features = rca
        edge = os.path.join(root, "models", "edge_candidate")
        self.ae_cfg = json.load(open(os.path.join(edge, "anomaly_config.json"), encoding="utf-8"))
        self.rca_cfg = json.load(open(os.path.join(edge, "rca_config.json"), encoding="utf-8"))
        self.ae = Int8Model(os.path.join(edge, "anomaly_int8.tflite"))
        self.rc = Int8Model(os.path.join(edge, "rca_int8.tflite"))
        self.scales = np.array(self.ae_cfg["scale"], dtype="float32")
        self.threshold = float(self.ae_cfg["threshold"])
        self.mean = np.array(self.rca_cfg["feature_mean"], dtype="float32")
        self.std = np.array(self.rca_cfg["feature_std"], dtype="float32")
        self.supported = list(self.rca_cfg["supported_classes"])
        self.hot = 0
        self.in_event = False

    def reset(self):
        self.hot = 0
        self.in_event = False

    def step(self, rows):
        df = pd.DataFrame(rows)
        x = ae_features(df, self.scales)
        if not np.isfinite(x).all():
            return None, None
        y = self.ae.run(x)
        score = float(np.mean((y - x) ** 2))
        self.hot = self.hot + 1 if score > self.threshold else 0
        is_anomaly = self.hot >= DEBOUNCE
        res = {
            "score": round(score, 4), "threshold": round(self.threshold, 4),
            "ratio": round(score / self.threshold, 2), "hot_min": self.hot,
            "debounce_min": DEBOUNCE, "is_anomaly": is_anomaly,
            "model": "Autoencoder INT8 + RCA INT8 (cùng file nạp xuống chip)",
        }
        new_event = None
        if is_anomaly:
            fr = self.rca_features(df).iloc[-1]
            v = fr.to_numpy("float32")
            if np.isfinite(v).all():
                norm = np.clip((v - self.mean) / self.std, -8, 8)
                p = self.rc.run(norm)
                best = max(self.supported, key=lambda i: p[i])
                conf = float(np.clip(p[best], 0, 1))
                cause = CAUSES[best] if conf >= MIN_CAUSE_CONFIDENCE else "khong_ro"
            else:
                conf, cause = 0.0, "khong_ro"
            res.update(cause=cause, cause_vi=CAUSE_VI[cause], confidence=round(conf, 2),
                       evidence=evidence_text(fr))
            if not self.in_event:
                new_event = res
        self.in_event = is_anomaly
        return res, new_event
