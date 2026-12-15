import os
os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL','2');os.environ.setdefault('OMP_NUM_THREADS','4')
import json,time,gc,sys,subprocess,joblib
from pathlib import Path
import numpy as np,pandas as pd
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor
from sklearn.svm import OneClassSVM
from sklearn.metrics import precision_recall_fscore_support,confusion_matrix
import lightgbm as lgb
from model_utils import R,save_json,dense_onnx,bench_onnx
from bench_native import run_score
E=R/'data/experiment';O=R/'models/stage1_candidates/anomaly';O.mkdir(parents=True,exist_ok=True)
def quality(score,thr,y,quiet,mask):
    pred=score>thr;known=mask&((y>0)|(quiet>0))
    if known.sum()==0:return {'precision':None,'recall':None,'f1':None,'n':0}
    pr,re,f,_=precision_recall_fscore_support(y[known],pred[known],average='binary',zero_division=0)
    return {'precision':float(pr),'recall':float(re),'f1':float(f),'n':int(known.sum()),'positive_windows':int(y[known].sum()),'quiet_windows':int((quiet[known]>0).sum()),'quiet_flag_rate':float(pred[mask&(quiet>0)].mean()) if np.any(mask&(quiet>0)) else None,'flag_rate_all_windows':float(pred[mask].mean()),'confusion':confusion_matrix(y[known],pred[known],labels=[0,1]).tolist(),'label_scope':'weak 30-minute activity anchors vs annotated quiet windows, not complete anomaly truth'}
def main():
    d=np.load(E/'anomaly_rca.npz');X=d['AE'];part=d['part'];weak=d['weak'];quiet=d['normal'];eligible=d['train_eligible'];tr=part==0;va=part==1;te=part==2
    rng=np.random.default_rng(42)
    # Same 4,000 reference training vectors for all unsupervised candidates.
    normal_idx=np.flatnonzero(tr&(eligible>0)&(weak==0))
    strength=np.max(np.abs(X[normal_idx]),axis=1);normal_idx=normal_idx[strength<=np.quantile(strength,.90)]
    if len(normal_idx)>4000:normal_idx=np.sort(rng.choice(normal_idx,4000,replace=False))
    np.save(O/'normal_train_indices.npy',normal_idx)
    scaler=StandardScaler().fit(X[normal_idx]);Z=scaler.transform(X).astype('float32');records=[]
    def rec(name,score,path,supervised=False,**extra):
        reference=score[va&(quiet>0)]
        ref_kind='annotated quiet reference'
        if len(reference)<50:reference=score[va&(weak==0)];ref_kind='unannotated background proxy, not certified normal'
        if len(reference)==0:raise ValueError('No validation reference for threshold')
        thr=float(np.quantile(reference,.995))
        r={'model':name,'supervised':supervised,'threshold':thr,'threshold_protocol':'99.5th percentile of validation reference','threshold_reference':ref_kind,'reference_n':len(reference),'normal_fit_n':len(normal_idx),'file':str(path.relative_to(R)),'model_bytes':path.stat().st_size,'val':quality(score,thr,weak,quiet,va),'test':quality(score,thr,weak,quiet,te),**extra}
        records.append(r);np.savez_compressed(O/(path.stem+'_scores.npz'),score=score,part=part,weak=weak,normal=quiet)
        save_json(R/'reports/anomaly_candidates.json',records);print('ANOMALY_RESULT',json.dumps(r),flush=True)
    med=np.median(X[normal_idx],axis=0);mad=np.maximum(1.4826*np.median(np.abs(X[normal_idx]-med),axis=0),.05)
    bundle={'kind':'zscore','scaler':None,'model':None,'median':med,'mad_scale':mad}
    p=O/'robust_zscore.joblib';joblib.dump(bundle,p);rec('Robust z-score',run_score(bundle,X),p)
    configs=[('Isolation Forest','iforest',IsolationForest(n_estimators=200,max_samples='auto',n_jobs=4,random_state=42)),('LOF','lof',LocalOutlierFactor(n_neighbors=30,novelty=True,n_jobs=4)),('One-Class SVM','svm',OneClassSVM(kernel='rbf',gamma='scale',nu=.02,cache_size=128))]
    for name,kind,m in configs:
        print('FIT',name,flush=True);m.fit(Z[normal_idx]);bundle={'kind':kind,'scaler':scaler,'model':m};p=O/(kind+'.joblib');joblib.dump(bundle,p);score=run_score(bundle,X);rec(name,score,p)
    import tensorflow as tf
    tf.config.threading.set_intra_op_parallelism_threads(4);tf.config.threading.set_inter_op_parallelism_threads(1);tf.keras.utils.set_random_seed(42)
    inp=tf.keras.Input((60,),name='x');z=inp
    for units in [256,128,16,128,256]:z=tf.keras.layers.Dense(units,activation='relu')(z)
    out=tf.keras.layers.Dense(60)(z);m=tf.keras.Model(inp,out);m.compile(optimizer=tf.keras.optimizers.Adam(.002),loss='mse')
    vx=X[va&(weak==0)&(eligible>0)]
    if len(vx)>4000:vx=vx[np.linspace(0,len(vx)-1,4000,dtype=int)]
    hist=m.fit(X[normal_idx],X[normal_idx],validation_data=(vx,vx),epochs=50,batch_size=128,verbose=2,callbacks=[tf.keras.callbacks.EarlyStopping(patience=6,restore_best_weights=True)])
    m.save(O/'autoencoder.keras');p=O/'autoencoder_fp32.onnx';dense_onnx(m,p)
    pred=m.predict(X,batch_size=512,verbose=0);score=np.mean((pred-X)**2,axis=1)
    rec('Autoencoder MLP',score,p,params=m.count_params(),architecture=[60,256,128,16,128,256,60],epochs=len(hist.history['loss']))
    # This supervised activity proxy is a reference, not an unsupervised competitor.
    labelled=tr&((weak>0)|(quiet>0));ind=np.flatnonzero(labelled)
    if len(ind)<200:raise ValueError('Insufficient labelled proxy windows for supervised reference')
    clf=lgb.LGBMClassifier(n_estimators=700,num_leaves=15,learning_rate=.04,min_child_samples=20,class_weight='balanced',random_state=42,n_jobs=4,verbosity=-1)
    knownva=va&((weak>0)|(quiet>0));clf.fit(X[ind],weak[ind],eval_set=[(X[knownva],weak[knownva])],callbacks=[lgb.early_stopping(60,verbose=False)])
    p=O/'lightgbm_supervised.joblib';joblib.dump({'kind':'classifier','scaler':None,'model':clf},p);rec('LightGBM classifier',clf.predict_proba(X)[:,1],p,True,labelled_train_n=len(ind))
    del m,pred;tf.keras.backend.clear_session();gc.collect()
    # Isolated native processes avoid confusing training allocations with model loading.
    inputfile=O/'benchmark_input.npy';np.save(inputfile,X[va][:1])
    for r in records:
        path=R/r['file']
        if path.suffix=='.onnx':
            feedfile=O/'ae_bench_input.npz';np.savez(feedfile,x=X[va][:1])
            out=O/'ae_benchmark.json'
            subprocess.run([sys.executable,str(R/'scripts/bench_onnx_cli.py'),'--paths',str(path),'--feeds',str(feedfile),'--out',str(out)],check=True)
            r['benchmark']=json.loads(out.read_text());r['benchmark']['runtime']='ONNX Runtime CPU, one thread'
        else:
            out=O/(path.stem+'_bench.json')
            subprocess.run([sys.executable,str(R/'scripts/bench_native.py'),'--model',str(path),'--input',str(inputfile),'--out',str(out)],check=True)
            r['benchmark']=json.loads(out.read_text())
        save_json(R/'reports/anomaly_candidates.json',records)
    rows=[]
    for r in records:rows.append({'model':r['model'],'supervised':r['supervised'],'val_weak_F1':r['val']['f1'],'test_weak_F1':r['test']['f1'],'val_weak_recall':r['val']['recall'],'test_weak_recall':r['test']['recall'],'test_quiet_flag_rate':r['test'].get('quiet_flag_rate'),'KiB':r['model_bytes']/1024,'p50_us':r['benchmark']['p50_us'],'p95_us':r['benchmark']['p95_us'],'RSS_load_delta_bytes':r['benchmark']['load_rss_delta_bytes'],'runtime':r['benchmark']['runtime']})
    pd.DataFrame(rows).to_csv(R/'reports/anomaly_candidates.csv',index=False)
    ranked=sorted([r for r in records if not r['supervised']],key=lambda r:(-(r['val']['f1'] or 0),r['model_bytes']))
    best=ranked[0]
    save_json(R/'reports/anomaly_selection.json',{'stage':2,'winner':best['model'],'criterion':'highest validation weak-label F1 among the five unsupervised candidates, smaller artifact breaks exact ties','test_used_for_selection':False,'ranking':[r['model'] for r in ranked],'supervised_reference_excluded_from_unsupervised_selection':True,'provisional':True,'reason':'Activity anchors and quiet annotations are weak labels. Must validate pollution events and sensor faults on the actual device before final product acceptance.'})
if __name__=='__main__':main()
