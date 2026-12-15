"""Measure V2 deployment artifacts in isolated CPU processes where applicable."""
import sys,os,json,subprocess
from pathlib import Path
import numpy as np,pandas as pd
from model_utils import R,save_json
P=R/'reports/anomaly_v21';O=R/'models/anomaly_v21/bench';O.mkdir(parents=True,exist_ok=True)
def main():
    rows=json.loads((P/'candidates_calibration.json').read_text());d=np.load(R/'data/experiment/anomaly_rca.npz');x=d['AE'][np.flatnonzero(d['part']==0)[:1]]
    np.save(O/'x.npy',x);cache={};result=[]
    for i,r in enumerate(rows):
        p=R/r['file'];key=str(p)
        if key not in cache:
            out=O/f'bench-{i}.json'
            if p.suffix=='.onnx':
                z=x.copy()
                if r.get('mask_tail',0):z[:,-r['mask_tail']:]=0
                feeds=O/f'feeds-{i}.npz';np.savez(feeds,x=z)
                subprocess.run([sys.executable,str(R/'scripts/bench_onnx_cli.py'),'--paths',str(p),'--feeds',str(feeds),'--out',str(out)],check=True,stdout=subprocess.DEVNULL)
                b=json.loads(out.read_text());b['runtime']='ORT CPU one thread, model only'
            elif p.suffix=='.joblib':
                env=os.environ.copy();env['OMP_NUM_THREADS']='1'
                subprocess.run([sys.executable,str(R/'scripts/bench_native.py'),'--model',str(p),'--input',str(O/'x.npy'),'--out',str(out)],env=env,check=True,stdout=subprocess.DEVNULL)
                b=json.loads(out.read_text())
            elif p.suffix=='.tflite':
                # Same helper/protocol as the prior compression benchmark.
                from compress_selected import infer_file
                _,b,_=infer_file(p,x);save_json(out,b)
            else:b={'runtime':'closed-form reference; not benchmarked as an ML artifact','p50_us':None,'p95_us':None,'load_rss_delta_bytes':None}
            cache[key]=b
        b=cache[key];result.append({**r,'benchmark':b})
    save_json(P/'candidates_measured.json',result)
    pd.DataFrame([{'model':r['model'],'supervised':r['supervised'],'cal_weak_recall':r['calibration']['recall'],'cal_weak_precision':r['calibration']['precision'],'cal_weak_f1':r['calibration']['f1'],'cal_quiet_flag_rate':r['calibration']['quiet_flag_rate'],'artifact_KiB':r['model_bytes']/1024,'params':r.get('params'),'p50_host_us':r['benchmark'].get('p50_us'),'p95_host_us':r['benchmark'].get('p95_us'),'RSS_load_delta_bytes':r['benchmark'].get('load_rss_delta_bytes'),'runtime':r['benchmark']['runtime']} for r in result]).to_csv(P/'candidates_measured.csv',index=False)
    print('MEASURED_V2_CANDIDATES',len(result))
if __name__=='__main__':main()
