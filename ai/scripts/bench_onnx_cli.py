import argparse,json,numpy as np
from model_utils import bench_onnx,save_json
ap=argparse.ArgumentParser();ap.add_argument('--paths',nargs='+',required=True);ap.add_argument('--feeds',required=True);ap.add_argument('--out',required=True);a=ap.parse_args()
d=np.load(a.feeds);feed={k:d[k] for k in d.files}
save_json(a.out,bench_onnx(a.paths,[feed for _ in a.paths]))
