import sys, json, numpy as np
from ai_edge_litert.interpreter import Interpreter
src, out = sys.argv[1], sys.argv[2]
it = Interpreter(model_path=src + "/anomaly_int8.tflite", experimental_preserve_all_tensors=True)
it.allocate_tensors()
T = {t["index"]: t for t in it.get_tensor_details()}
ops = [o for o in it._get_ops_details() if o["op_name"] == "FULLY_CONNECTED"]
cfg = json.load(open(src + "/anomaly_config.json"))
L = ["#pragma once", "#include <stdint.h>", ""]
for k, o in enumerate(ops):
    xi, wi, bi = o["inputs"]; yi = o["outputs"][0]
    w = it.get_tensor(wi).astype(np.int8); b = it.get_tensor(bi).astype(np.int32)
    xs, xz = T[xi]["quantization_parameters"]["scales"][0], int(T[xi]["quantization_parameters"]["zero_points"][0])
    ws = T[wi]["quantization_parameters"]["scales"]
    ys, yz = T[yi]["quantization_parameters"]["scales"][0], int(T[yi]["quantization_parameters"]["zero_points"][0])
    nout, nin = w.shape
    relu = 1 if k < len(ops) - 1 else 0
    mult = [float(np.float64(xs) * np.float64(s) / np.float64(ys)) for s in ws]
    L.append(f"#define AE{k}_IN {nin}")
    L.append(f"#define AE{k}_OUT {nout}")
    L.append(f"static const int8_t AE{k}_W[{nout * nin}] = {{{','.join(map(str, w.reshape(-1)))}}};")
    L.append(f"static const int32_t AE{k}_B[{nout}] = {{{','.join(map(str, b))}}};")
    L.append(f"static const double AE{k}_M[{nout}] = {{{','.join(repr(m) for m in mult)}}};")
    L.append(f"#define AE{k}_XZ {xz}")
    L.append(f"#define AE{k}_YZ {yz}")
    L.append(f"#define AE{k}_RELU {relu}")
    if k == 0:
        L.append(f"#define AE_IN_SCALE {float(xs)!r}f")
        L.append(f"#define AE_IN_ZP {xz}")
    if k == len(ops) - 1:
        L.append(f"#define AE_OUT_SCALE {float(ys)!r}f")
        L.append(f"#define AE_OUT_ZP {yz}")
L.append(f"#define AE_THRESHOLD {cfg['threshold']!r}f")
L.append(f"#define AE_N_LAYERS {len(ops)}")
open(out, "w").write("\n".join(L) + "\n")
print("layers", len(ops))
