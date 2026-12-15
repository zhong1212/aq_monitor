import os
os.environ.setdefault('OMP_NUM_THREADS','1');os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL','2')
import sys,json,subprocess,joblib
import numpy as np,onnxruntime as ort
from model_utils import R,save_json
def main():
    O=R/'models/cloud_selected';S=R/'models/stage1_candidates/forecast';cfg=json.loads((O/'config.json').read_text());d=np.load(R/'data/experiment/forecast.npz');X=d['X'];part=d['part'];ix=np.r_[np.flatnonzero(part==1)[::max(1,np.sum(part==1)//256)][:256],np.flatnonzero(part==2)[::max(1,np.sum(part==2)//256)][:256]]
    if cfg['kind']=='persistence':save_json(R/'reports/forecast_final_export.json',{'passed':True,'kind':'persistence','note':'No model file or learned inference needed'});return
    paths=[O/p for p in cfg['files']];opts=ort.SessionOptions();opts.intra_op_num_threads=1;sessions=[ort.InferenceSession(str(p),sess_options=opts) for p in paths]
    if cfg['kind'] in ['ridge','lightgbm']:
        x=X[ix][:,cfg['features']];feeds={'x':x};actual=np.column_stack([s.run(None,feeds)[0].reshape(-1) for s in sessions]) if cfg['kind']=='lightgbm' else sessions[0].run(None,feeds)[0]
        if cfg['kind']=='ridge':expected=joblib.load(S/'ridge.joblib').predict(X[ix])
        else:
            import lightgbm as lgb
            expected=np.column_stack([lgb.Booster(model_file=str(O/(t+'.txt'))).predict(x,num_threads=1) for t in cfg['target_order']])
    else:
        import tensorflow as tf
        sc=np.load(O/'sequence_scaler.npz');seq=d['seq'][ix];seq[:,:,:3]=np.log1p(np.maximum(seq[:,:,:3],0));seq=(seq-sc['mean'])/sc['std'];clock=d['clock'][ix];feeds={'seq':seq,'clock':clock};actual=sessions[0].run(None,feeds)[0]*sc['target_scale']
        m=tf.keras.models.load_model(O/'sequence_model.keras');expected=m(feeds,training=False).numpy()*sc['target_scale']
    diff=np.abs(actual-expected);maximum=float(diff.max());assert maximum<.05,f'ONNX parity failed {maximum}'
    inputfile=O/'final_bench_input.npz';np.savez(inputfile,**{k:v[:1] for k,v in feeds.items()});out=O/'final_benchmark.json';subprocess.run([sys.executable,str(R/'scripts/bench_onnx_cli.py'),'--paths',*[str(p) for p in paths],'--feeds',str(inputfile),'--out',str(out)],check=True)
    save_json(R/'reports/forecast_final_export.json',{'passed':True,'kind':cfg['kind'],'n_vectors':len(ix),'max_abs_output_error':maximum,'per_target_max_abs_error':dict(zip(cfg['target_order'],diff.max(axis=0).tolist())),'tolerance_absolute_units':.05,'benchmark':json.loads(out.read_text()),'note':'Parity check on 256 validation + 256 test vectors. Test was not used to choose a different model.'})
    print('FINAL_ONNX_PARITY',maximum)
if __name__=='__main__':main()
