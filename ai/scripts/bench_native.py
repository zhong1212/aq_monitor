import os,sys,json,time,argparse
os.environ.setdefault('OMP_NUM_THREADS','1')
import numpy as np,psutil,joblib
from pathlib import Path
from model_utils import save_json
def run_score(bundle,x):
    kind=bundle['kind']
    if kind=='zscore':return np.max(np.abs((x-bundle['median'])/bundle['mad_scale']),axis=1)
    z=bundle['scaler'].transform(x) if bundle.get('scaler') is not None else x
    m=bundle['model']
    if kind=='rca':return m.predict_proba(z)
    if kind=='classifier':return m.predict_proba(z)[:,1]
    return -m.score_samples(z) if kind!='svm' else -m.decision_function(z)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--model',required=True);ap.add_argument('--input',required=True);ap.add_argument('--out',required=True);a=ap.parse_args()
    process=psutil.Process();base=process.memory_info().rss
    bundle=joblib.load(a.model);x=np.load(a.input).astype('float32')
    if bundle.get('model') is not None and hasattr(bundle['model'],'n_jobs'):bundle['model'].n_jobs=1
    for _ in range(100):run_score(bundle,x)
    peak=process.memory_info().rss;t=[]
    for i in range(1000):
        st=time.perf_counter_ns();run_score(bundle,x);t.append((time.perf_counter_ns()-st)/1000)
        if i%25==0:peak=max(peak,process.memory_info().rss)
    save_json(a.out,{'n':1000,'warmup':100,'p50_us':float(np.percentile(t,50)),'p95_us':float(np.percentile(t,95)),'p99_us':float(np.percentile(t,99)),'process_rss_before_load_bytes':base,'process_rss_after_load_bytes':peak,'load_rss_delta_bytes':max(0,peak-base),'model_bytes':Path(a.model).stat().st_size,'runtime':'native Python / sklearn, single-sample; not ESP32','threads_env':1})
if __name__=='__main__':main()
