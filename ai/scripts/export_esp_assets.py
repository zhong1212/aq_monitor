from pathlib import Path
import json,struct,numpy as np
from model_utils import R,save_json,sha
D=R/'models/edge_candidate';M=R/'firmware/main';M.mkdir(parents=True,exist_ok=True)
def values(data):return ','.join(str(int(x)) for x in np.asarray(data).reshape(-1))
def main():
    h=['#pragma once','#include <stdint.h>','#include <stddef.h>'];cc=['#include "model_assets.h"']
    for name in ['anomaly','rca']:
        blob=(D/(name+'_int8.tflite')).read_bytes();v=np.load(D/(name+'_smoke_vectors.npz'))
        for label,c_type,data in [('model','uint8_t',np.frombuffer(blob,dtype=np.uint8)),('smoke_input','int8_t',v['input']),('smoke_output','int8_t',v['output'])]:
            ident=name+'_'+label;h.append(f'extern const {c_type} {ident}[];');cc.append(f'alignas(16) const {c_type} {ident}[] = {{{values(data)}}};')
        h.append(f'extern const size_t {name}_model_len;');cc.append(f'const size_t {name}_model_len = {len(blob)};')
        h.append(f'#define {name.upper()}_OUTPUT_DIM {v["output"].shape[1]}')
        (D/(name+'_smoke_vectors.bin')).write_bytes(b'AQE1'+struct.pack('<HHH',20,v['input'].shape[1],v['output'].shape[1])+v['input'].tobytes()+v['output'].tobytes())
    cf=lambda v:repr(float(v))+'f'
    ring=np.load(R/'data/experiment/golden_feature_rings.npz')['rings'][0]
    h.append('extern const float golden_raw_ring[80][6];')
    cc.append('const float golden_raw_ring[80][6] = {'+','.join('{'+','.join(cf(v) for v in row)+'}' for row in ring)+'};')
    (M/'model_assets.h').write_text('\n'.join(h));(M/'model_assets.cc').write_text('\n'.join(cc))
    c=json.loads((D/'anomaly_config.json').read_text());r=json.loads((D/'rca_config.json').read_text())
    supported=sum(1<<int(i) for i in r['supported_classes'])
    features=['#pragma once',f'#define AQ_ANOMALY_RECONSTRUCTION {int(c["kind"]=="reconstruction")}',f'#define AQ_ANOMALY_THRESHOLD {cf(c["threshold"])}',f'#define AQ_SUPPORTED_CAUSE_MASK {supported}','static const float aq_rca_mean[21] = {'+','.join(cf(v) for v in r['feature_mean'])+'};','static const float aq_rca_std[21] = {'+','.join(cf(v) for v in r['feature_std'])+'};']
    (M/'model_config.h').write_text('\n'.join(features))
    manifest={'manifest_schema':2,'version':'0.1.0+dalton.processed','target':'esp32s3','min_fw':'0.1.0','input_schema':'aq-v2','runtime_abi':'TFLM-131773e6','feature_version':'ae-feat-1','status':'local candidate, not published/signed or measured on ESP32','files':{p.name:{'size_bytes':p.stat().st_size,'sha256':sha(p)} for p in D.glob('*') if p.is_file() and p.name!='manifest.json'}}
    save_json(D/'manifest.json',manifest);print('EXPORTED ESP ASSETS',len(cc),'definitions')
if __name__=='__main__':main()
