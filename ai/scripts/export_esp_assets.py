from pathlib import Path
import json,struct,numpy as np
from model_utils import R,save_json,sha
D=R/'models/edge_candidate';M=R/'firmware/main';M.mkdir(parents=True,exist_ok=True)
def values(data):return ','.join(str(int(x)) for x in np.asarray(data).reshape(-1))
def main():
    h=['#pragma once','#include <stdint.h>','#include <stddef.h>'];cc=['#include "model_assets.h"']
    config=json.loads((D/'anomaly_config.json').read_text())
    if config['kind'] != 'reconstruction' or config['output_dim'] != 60:
        raise ValueError('This firmware requires the 60-output Autoencoder')
    blob=(D/'anomaly_int8.tflite').read_bytes()
    with np.load(D/'anomaly_smoke_vectors.npz') as vectors:
        inputs, outputs = vectors['input'], vectors['output']
    if inputs.shape != (20, 60) or outputs.shape != (20, 60):
        raise ValueError('Expected 20 Autoencoder input/output vectors of width 60')
    for ident,c_type,data in [('anomaly_model','uint8_t',np.frombuffer(blob,dtype=np.uint8)),
                              ('anomaly_smoke_input','int8_t',inputs),('anomaly_smoke_output','int8_t',outputs)]:
        h.append(f'extern const {c_type} {ident}[];')
        cc.append(f'alignas(16) const {c_type} {ident}[] = {{{values(data)}}};')
    h.extend(['extern const size_t anomaly_model_len;', '#define ANOMALY_OUTPUT_DIM 60'])
    cc.append(f'const size_t anomaly_model_len = {len(blob)};')
    (D/'anomaly_smoke_vectors.bin').write_bytes(b'AQE1'+struct.pack('<HHH',20,60,60)+inputs.tobytes()+outputs.tobytes())
    cf=lambda v:repr(float(v))+'f'
    ring=np.load(R/'data/experiment/golden_feature_rings.npz')['rings'][0]
    h.append('extern const float golden_raw_ring[80][6];')
    cc.append('const float golden_raw_ring[80][6] = {'+','.join('{'+','.join(cf(v) for v in row)+'}' for row in ring)+'};')
    (M/'model_assets.h').write_text('\n'.join(h)+'\n');(M/'model_assets.cc').write_text('\n'.join(cc)+'\n')
    features=['#pragma once',f'#define AQ_ANOMALY_THRESHOLD {cf(config["threshold"])}',
              f'#define AQ_AI_CADENCE_MS {1000 * config["cadence_seconds"]}',
              f'#define AQ_AI_CONFIRM_MINUTES {config["debounce_minutes"]}']
    (M/'model_config.h').write_text('\n'.join(features)+'\n')
    files=('anomaly_config.json','anomaly_int8.tflite','anomaly_smoke_vectors.bin','anomaly_smoke_vectors.npz')
    manifest={'manifest_schema':2,'version':config['version'],'target':'esp32s3','min_fw':'0.1.1','input_schema':'aq-v2','runtime_abi':'TFLM-131773e6','feature_version':'ae-feat-1','status':'unsigned local model bundle','files':{name:{'size_bytes':(D/name).stat().st_size,'sha256':sha(D/name)} for name in files}}
    save_json(D/'manifest.json',manifest);print('EXPORTED ESP ASSETS',len(cc),'definitions')
if __name__=='__main__':main()
