import os
os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL','2');os.environ.setdefault('OMP_NUM_THREADS','4')
import json,time,sys,gc,joblib,subprocess
from pathlib import Path
import numpy as np,pandas as pd
import lightgbm as lgb
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge
from skl2onnx import convert_sklearn
from skl2onnx.common.data_types import FloatTensorType
from onnxmltools import convert_lightgbm
from onnxmltools.convert.common.data_types import FloatTensorType as LFloat
from model_utils import R,save_json,sha,sequence_onnx,bench_onnx
E=R/'data/experiment';OUT=R/'models/stage1_candidates/forecast';OUT.mkdir(parents=True,exist_ok=True)
TARGETS=['pm25_d30','pm25_d60','co2_d30','co2_d60']
def main():
    t=time.time();data=np.load(E/'forecast.npz');X=data['X'];Y=data['Y'];part=data['part'];clock=data['clock'];tr=part==0;va=part==1;te=part==2
    baseline=np.maximum(np.mean(np.abs(Y[va]),axis=0),1e-6);records=[]
    def record(name,pred,files,**extra):
        vm=np.mean(np.abs(pred[va]-Y[va]),axis=0);tm=np.mean(np.abs(pred[te]-Y[te]),axis=0)
        rec={'model':name,'val_mae':dict(zip(TARGETS,map(float,vm))),'test_mae':dict(zip(TARGETS,map(float,tm))),'selection_val_mean_ratio':float(np.mean(vm/baseline)),'files':[str(p.relative_to(R)) for p in files],'model_bytes':sum(p.stat().st_size for p in files),**extra};records.append(rec);save_json(R/'reports/forecast_candidates.json',records);print('RESULT',json.dumps(rec),flush=True)
    record('Persistence',np.zeros_like(Y),[],params=0)
    best=None
    for alpha in [.1,1.,10.]:
        m=make_pipeline(StandardScaler(),Ridge(alpha=alpha)).fit(X[tr],Y[tr]);v=np.mean(np.abs(m.predict(X[va])-Y[va]),axis=0)
        s=float(np.mean(v/baseline))
        if best is None or s<best[0]:best=(s,m,alpha)
    m=best[1];p=OUT/'ridge.onnx';p.write_bytes(convert_sklearn(m,initial_types=[('x',FloatTensorType([None,45]))],target_opset=17).SerializeToString());joblib.dump(m,OUT/'ridge.joblib')
    record('Ridge',m.predict(X),[p],alpha=best[2])
    boosters=[];files=[];pred=np.empty_like(Y)
    for k,target in enumerate(TARGETS):
        m=lgb.LGBMRegressor(objective='l1',learning_rate=.04,num_leaves=31,min_child_samples=50,n_estimators=1600,colsample_bytree=.9,subsample=.8,subsample_freq=1,reg_lambda=1,n_jobs=4,random_state=42,verbosity=-1)
        m.fit(X[tr],Y[tr,k],eval_set=[(X[va],Y[va,k])],callbacks=[lgb.early_stopping(70,verbose=False)])
        pred[:,k]=m.predict(X);m.booster_.save_model(str(OUT/(target+'.txt')))
        p=OUT/(target+'.onnx');onn=convert_lightgbm(m,initial_types=[('x',LFloat([None,45]))],target_opset=15);p.write_bytes(onn.SerializeToString());files.append(p);boosters.append(m)
    joblib.dump(boosters,OUT/'lightgbm.joblib');record('LightGBM',pred,files,trees=[m.best_iteration_ for m in boosters],n_features=45)
    import tensorflow as tf
    tf.config.threading.set_intra_op_parallelism_threads(4);tf.config.threading.set_inter_op_parallelism_threads(1)
    seq=data['seq'];seq[:,:,:3]=np.log1p(np.maximum(seq[:,:,:3],0));mu=seq[tr].mean(axis=(0,1));sd=seq[tr].std(axis=(0,1)).clip(.001);seq=(seq-mu)/sd
    ys=Y[tr].std(axis=0).clip(.1);target=Y/ys
    np.savez(OUT/'sequence_scaler.npz',mean=mu,std=sd,target_scale=ys)
    for kind in ['GRU','LSTM','CNN1D']:
        tf.keras.utils.set_random_seed(42)
        inp=tf.keras.Input((60,6),name='seq');ci=tf.keras.Input((2,),name='clock')
        if kind=='GRU':z=tf.keras.layers.GRU(16,reset_after=True)(inp)
        elif kind=='LSTM':z=tf.keras.layers.LSTM(16)(inp)
        else:
            z=tf.keras.layers.Conv1D(16,5,padding='same',activation='relu')(inp);z=tf.keras.layers.Conv1D(16,5,strides=2,padding='same',activation='relu')(z);z=tf.keras.layers.GlobalAveragePooling1D()(z)
        z=tf.keras.layers.Concatenate()([z,ci]);z=tf.keras.layers.Dense(16,activation='relu')(z);out=tf.keras.layers.Dense(4)(z)
        m=tf.keras.Model([inp,ci],out);m.compile(optimizer=tf.keras.optimizers.Adam(.002),loss='mae')
        hist=m.fit({'seq':seq[tr],'clock':clock[tr]},target[tr],validation_data=({'seq':seq[va],'clock':clock[va]},target[va]),batch_size=256,epochs=20,verbose=2,callbacks=[tf.keras.callbacks.EarlyStopping(patience=3,restore_best_weights=True)])
        m.save(OUT/(kind.lower()+'.keras'))
        pred=m.predict({'seq':seq,'clock':clock},batch_size=512,verbose=0)*ys
        p=OUT/(kind.lower()+'.onnx');sequence_onnx(m,kind,p)
        import onnxruntime as ort
        sess=ort.InferenceSession(str(p));check=sess.run(None,{'seq':seq[va][:128],'clock':clock[va][:128]})[0]*ys
        parity=float(np.max(np.abs(check-pred[va][:128])))
        if parity>.1:raise ValueError(f'{kind} ONNX parity fail {parity}')
        record(kind,pred,[p],params=m.count_params(),epochs=len(hist.history['loss']),onnx_max_abs_error=parity)
        del m;tf.keras.backend.clear_session();gc.collect()
    # Stage 1: no pruning, distillation or quantization before this comparison.
    for rec in records:
        if not rec['files']:
            rec['benchmark']={'model_bytes':0,'note':'Persistence returns the current value, no model runtime'};continue
        files=[R/p for p in rec['files']]
        if rec['model'] in ['GRU','LSTM','CNN1D']:feeds=[{'seq':seq[va][:1].astype('float32'),'clock':clock[va][:1].astype('float32')}]
        else:feeds=[{'x':X[va][:1].astype('float32')} for _ in files]
        feedfile=OUT/(rec['model'].lower()+'_bench_input.npz');np.savez(feedfile,**feeds[0])
        resultfile=OUT/(rec['model'].lower()+'_benchmark.json')
        subprocess.run([sys.executable,str(R/'scripts/bench_onnx_cli.py'),'--paths',*[str(p) for p in files],'--feeds',str(feedfile),'--out',str(resultfile)],check=True)
        rec['benchmark']=json.loads(resultfile.read_text())
        save_json(R/'reports/forecast_candidates.json',records)
    table=[]
    for r in records:
        table.append({'model':r['model'],**{'val_'+k:v for k,v in r['val_mae'].items()},**{'test_'+k:v for k,v in r['test_mae'].items()},'val_mean_ratio':r['selection_val_mean_ratio'],'KiB':r['model_bytes']/1024,**{k:r.get('benchmark',{}).get(k) for k in ['p50_us','p95_us','load_rss_delta_bytes']}})
    pd.DataFrame(table).to_csv(R/'reports/forecast_candidates.csv',index=False)
    # Select from validation ONLY. Test values do not choose the winner.
    ranked=sorted(records,key=lambda r:r['selection_val_mean_ratio']);winner=ranked[0]
    per_target={k:min(records,key=lambda r:r['val_mae'][k])['model'] for k in TARGETS}
    save_json(R/'reports/forecast_selection.json',{'stage':2,'criterion':'lowest mean validation MAE / Persistence MAE across four targets','winner':winner['model'],'val_ratio':winner['selection_val_mean_ratio'],'per_target_val_winner':per_target,'test_used_for_selection':False,'elapsed_seconds':time.time()-t,'notes':'This is a DALTON Processed benchmark, not ESP32 latency. Do not override the winner to match a preferred architecture.'})
if __name__=='__main__':main()
