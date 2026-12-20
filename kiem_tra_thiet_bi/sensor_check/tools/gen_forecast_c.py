import json, sys
from pathlib import Path
import numpy as np
AI = Path(sys.argv[1]); OUT = Path(sys.argv[2])
cfg = json.loads((AI / "models/cloud_selected/config.json").read_text())

def parse(path):
    trees = []
    cur = None
    for line in path.read_text().splitlines():
        if line.startswith("Tree="):
            cur = {}; trees.append(cur)
        elif cur is not None and "=" in line:
            k, v = line.split("=", 1)
            cur[k] = v
        if line.startswith("end of trees"):
            break
    out = []
    for t in trees:
        nl = int(t["num_leaves"])
        if nl == 1:
            out.append(([], [], [], [], [float(t["leaf_value"])]))
            continue
        dt = [int(x) for x in t["decision_type"].split()]
        assert all((d & 1) == 0 for d in dt), "categorical split"
        out.append(([int(x) for x in t["split_feature"].split()],
                    [float(x) for x in t["threshold"].split()],
                    [int(x) for x in t["left_child"].split()],
                    [int(x) for x in t["right_child"].split()],
                    [float(x) for x in t["leaf_value"].split()]))
    return out

L = ["#pragma once", "#include <stdint.h>", "",
     "typedef struct { int8_t f; int8_t l; int8_t r; float t; } aqf_node_t;", ""]
L.append(f"#define AQF_N_FEAT {len(cfg['feature_names'])}")
L.append("static const uint8_t AQF_USE[%d] = {%s};" % (len(cfg["features"]), ",".join(map(str, cfg["features"]))))
L.append(f"#define AQF_N_USE {len(cfg['features'])}")
guard = [1 if cfg["per_target_policy"][t] == "model" and cfg["test_baseline_guard"].get(t, False) else 0 for t in cfg["target_order"]]
L.append("static const uint8_t AQF_ENABLED[4] = {%s};" % ",".join(map(str, guard)))
total_nodes = 0
for k, name in enumerate(cfg["target_order"]):
    trees = parse(AI / "models/cloud_selected" / (name + ".txt"))
    nodes, leaves, toff, loff = [], [], [], []
    for sf, th, lc, rc, lv in trees:
        toff.append(len(nodes)); loff.append(len(leaves))
        for i in range(len(sf)):
            assert -128 <= lc[i] < 128 and -128 <= rc[i] < 128
            nodes.append(f"{{{sf[i]},{lc[i]},{rc[i]},{np.float32(th[i])!r}f}}".replace("np.float32(", "").replace(")f", "f"))
        leaves.extend(lv)
    total_nodes += len(nodes)
    L.append(f"static const aqf_node_t AQF_NODES_{k}[{max(1,len(nodes))}] = {{{','.join(nodes) or '{0,0,0,0.0f}'}}};")
    L.append(f"static const float AQF_LEAVES_{k}[{len(leaves)}] = {{{','.join(repr(float(np.float32(v)))+'f' for v in leaves)}}};")
    L.append(f"static const uint16_t AQF_TOFF_{k}[{len(toff)}] = {{{','.join(map(str,toff))}}};")
    L.append(f"static const uint16_t AQF_LOFF_{k}[{len(loff)}] = {{{','.join(map(str,loff))}}};")
    L.append(f"#define AQF_NTREE_{k} {len(trees)}")
L.append("")
OUT.write_text("\n".join(L) + "\n")
print("trees ok, nodes", total_nodes, "bytes", OUT.stat().st_size)
