"""V2 benchmark, selection, quantization; no fabricated ground truth.

Original activity labels stay unchanged. New normal-proxy training is balanced
by site and model early stopping uses only chronological inner-TRAIN data.
Thresholds use a fixed quiet flag budget on calibration. A candidate is frozen
before scoring forward validation and the previously observed original test.
"""
import os
os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL','2');os.environ.setdefault('OMP_NUM_THREADS','4')
import json,time,shutil,joblib,subprocess,sys,hashlib
from pathlib import Path
import numpy as np,pandas as pd
from sklearn.metrics import precision_recall_fscore_support
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor
from sklearn.svm import OneClassSVM
from sklearn.preprocessing import StandardScaler
import tensorflow as tf
from model_utils import R,save_json,sha,dense_onnx
from compress_selected import net,convert,representative,infer_file
from bench_native import run_score

E=R/'data/experiment';O=R/'models/anomaly_v2';P=R/'reports/anomaly_v2'
O.mkdir(parents=True,exist_ok=True);P.mkdir(parents=True,exist_ok=True)

def metric(s,t,y,q):
    known=(y>0)|(q>0);p=s>t
    pr,re,f,_=precision_recall_fscore_support(y[known],p[known],average='binary',zero_division=0)
    return {'precision':float(pr),'recall':float(re),'f1':float(f),'positive_windows':int((y>0).sum()),'quiet_windows':int((q>0).sum()),'quiet_flags':int((p&(q>0)).sum()),'quiet_flag_rate':float(p[q>0].mean()) if (q>0).any() else None,'flag_fraction_all_origins':float(p.mean())}

def threshold_budget(s,q,budget=.02):
    z=np.sort(s[q>0]);assert len(z)>=50
    allowed=int(np.floor(len(z)*budget));return float(z[-allowed-1] if allowed else z[-1])

def balanced_sample(indices,meta,cap,rng):
    groups=[g.index.to_numpy() for _,g in meta.loc[indices].groupby('site',sort=True)]
    # Round-robin across shuffled site queues, capped equally before overflow.
    groups=[rng.permutation(g) for g in groups];picked=[];j=0
    while len(picked)<cap:
        added=0
        for g in groups:
            if j<len(g):picked.append(g[j]);added+=1
            if len(picked)>=cap:break
        if not added:break
        j+=1
    return np.sort(np.array(picked,dtype=int))

def main():
    start=time.time();tf.keras.utils.set_random_seed(20261216)
    d=np.load(E/'anomaly_rca.npz');X=d['AE'];part=d['part'];weak=d['weak'];quiet=d['normal'];meta=pd.read_csv(E/'origins.csv.gz');meta.ts=pd.to_datetime(meta.ts)
    protocol={'version':'anomaly-v2-1','seed':20261216,'target_labels':'unchanged DALTON weak activity windows; NOT verified pollution ground truth','normal_fit_cap':8000,'normal_stop_cap':2000,'normal_curation':'exclude mapped activity neighbourhood; trim top 5% absolute deviation within each site; balance sites; still normal proxy','early_stop':'forward inner split within original TRAIN, 80-minute purge on both sides','calibration':'earlier original VALIDATION, same per-site cutoffs as recovery experiment','quiet_flag_budget':.02,'selection':'highest calibration weak recall among unsupervised candidates at <=2% calibration quiet flags; tie lower all-origin flag rate, then bytes','candidates':['V1 AE INT8 frozen','Robust z-score V2','Isolation Forest V2','LOF V2','One-Class SVM V2','AE balanced 8','AE bottleneck 3','Denoising AE 4','Denoising masked AE 8','Weak MLP reference (supervised)'],'max_epochs':45,'batch_size':256,'test_used_for_selection':False,'note':'Original test and original validation were observed in V1. These are reused benchmark splits, not a new independent acceptance test.'}
    save_json(P/'protocol.json',protocol)
    # Build disjoint inner train/stop sets. No original validation enters fit.
    rng=np.random.default_rng(protocol['seed']);fi=[];si=[]
    for site,g in meta[part==0].groupby('site',sort=True):
        cut=g.ts.sort_values().iloc[int(len(g)*.8)];ids=g.index.to_numpy()
        eligible=ids[(d['train_eligible'][ids]>0)&(weak[ids]==0)]
        if not len(eligible):continue
        strength=np.max(np.abs(X[eligible]),axis=1);eligible=eligible[strength<=np.quantile(strength,.95)]
        fi.extend(eligible[meta.ts.iloc[eligible].to_numpy()<(cut-pd.Timedelta(minutes=80)).to_datetime64()])
        si.extend(eligible[meta.ts.iloc[eligible].to_numpy()>=(cut+pd.Timedelta(minutes=80)).to_datetime64()])
    fit=balanced_sample(fi,meta,8000,rng);stop=balanced_sample(si,meta,2000,rng)
    assert len(fit)>1000 and len(stop)>200 and np.all(part[fit]==0) and np.all(part[stop]==0) and not np.intersect1d(fit,stop).size
    vi=np.flatnonzero(part==1);recovery=np.load(R/'reports/anomaly_recovery/validation_scores.npz');assert np.array_equal(vi,recovery['origin_indices'])
    calmask=recovery['calibration'];evmask=recovery['forward_eval'];xc=X[vi][calmask];yc=weak[vi][calmask];qc=quiet[vi][calmask]
    np.savez_compressed(O/'fit_indices.npz',fit=fit,stop=stop)
    save_json(P/'fit_summary.json',{'fit_n':len(fit),'stop_n':len(stop),'fit_sites':meta.loc[fit].site.value_counts().to_dict(),'stop_sites':meta.loc[stop].site.value_counts().to_dict(),'calibration_origins':int(calmask.sum()),'forward_validation_origins':int(evmask.sum()),'test_used_for_fit':False})
    records=[];scores={};loaders={};models={}
    def register(name,kind,score,path,supervised=False,**extra):
        threshold=threshold_budget(score[calmask],qc)
        rec={'model':name,'kind':kind,'supervised':supervised,'threshold':threshold,'calibration':metric(score[calmask],threshold,yc,qc),'file':str(path.relative_to(R)),'model_bytes':path.stat().st_size,**extra}
        records.append(rec);scores[name]=score;save_json(P/'candidates_calibration.json',records);print('V2_CANDIDATE',json.dumps(rec),flush=True)
    # Frozen baseline: score cache is checked against the current V1 model hash.
    old=R/'models/edge_candidate/anomaly_int8.tflite';diag=json.loads((R/'reports/anomaly_recovery/diagnosis.json').read_text(encoding='utf-8'));assert sha(old)==diag['model_sha256']
    register('V1 AE INT8 frozen','v1',recovery['mse_mean'],old,params=4484,training='prior V1 fit, frozen baseline')
    med=np.median(X[fit],axis=0);mad=np.maximum(1.4826*np.median(np.abs(X[fit]-med),axis=0),.05)
    bundle={'kind':'zscore','scaler':None,'model':None,'median':med,'mad_scale':mad};p=O/'robust.joblib';joblib.dump(bundle,p);loaders['Robust z-score V2']=bundle
    register('Robust z-score V2','robust',run_score(bundle,X[vi]),p,params=120)
    sc=StandardScaler().fit(X[fit]);z=sc.transform(X[vi]).astype('float32');zt=sc.transform(X[fit]).astype('float32')
    for name,kind,m in [('Isolation Forest V2','iforest',IsolationForest(n_estimators=200,n_jobs=4,random_state=42)),('LOF V2','lof',LocalOutlierFactor(n_neighbors=30,novelty=True,n_jobs=4)),('One-Class SVM V2','svm',OneClassSVM(nu=.02,gamma='scale',cache_size=128))]:
        m.fit(zt);b={'kind':kind,'scaler':sc,'model':m};p=O/(kind+'.joblib');joblib.dump(b,p);loaders[name]=b
        register(name,kind,run_score(b,X[vi]),p,params=None)
    for idx,(name,sizes,noise,drop) in enumerate([('AE balanced 8',[60,32,8,32,60],0,0),('AE bottleneck 3',[60,24,3,24,60],0,0),('Denoising AE 4',[60,32,4,32,60],.15,0),('Denoising masked AE 8',[60,32,8,32,60],.10,.15)]):
        tf.keras.utils.set_random_seed(100+idx)
        inp=tf.keras.Input((60,));z=inp
        if noise:z=tf.keras.layers.GaussianNoise(noise)(z)
        if drop:z=tf.keras.layers.Dropout(drop)(z)
        for n in sizes[1:-1]:z=tf.keras.layers.Dense(n,activation='relu',kernel_regularizer=tf.keras.regularizers.l2(1e-5))(z)
        out=tf.keras.layers.Dense(60)(z);m=tf.keras.Model(inp,out);m.compile(optimizer=tf.keras.optimizers.Adam(.001),loss='mse')
        hist=m.fit(X[fit],X[fit],validation_data=(X[stop],X[stop]),epochs=45,batch_size=256,verbose=2,callbacks=[tf.keras.callbacks.EarlyStopping(patience=6,restore_best_weights=True)])
        # Export only inference Dense layers, excluding training noise/dropout.
        plain=net(sizes)
        for dest,source in zip([l for l in plain.layers if isinstance(l,tf.keras.layers.Dense)],[l for l in m.layers if isinstance(l,tf.keras.layers.Dense)]):dest.set_weights(source.get_weights())
        stem=['ae8','ae3','dae4','dae8mask'][idx];plain.save(O/(stem+'.keras'));p=O/(stem+'.onnx');dense_onnx(plain,p);models[name]=plain
        pred=plain.predict(X[vi],batch_size=1024,verbose=0);score=((pred-X[vi])**2).mean(axis=1)
        register(name,'reconstruction',score,p,params=plain.count_params(),architecture=sizes,epochs=len(hist.history['loss']),noise=noise,dropout=drop)
    # Supervised weak-label reference is recorded separately, never called AE.
    tf.keras.utils.set_random_seed(202);i=np.flatnonzero((part==0)&((weak>0)|(quiet>0)))
    # The model is built with the requested sigmoid directly for clear export.
    inp=tf.keras.Input((60,));z=tf.keras.layers.Dense(16,activation='relu')(inp);m=tf.keras.Model(inp,tf.keras.layers.Dense(1,activation='sigmoid')(z));m.compile(optimizer=tf.keras.optimizers.Adam(.001),loss='binary_crossentropy')
    counts=np.bincount(weak[i],minlength=2);weights=len(i)/(2*np.maximum(counts,1));sample=weights[weak[i]]
    m.fit(X[i],weak[i,None],sample_weight=sample,epochs=25,batch_size=128,verbose=0)
    m.save(O/'weak_mlp.keras');p=O/'weak_mlp.onnx';dense_onnx(m,p);models['Weak MLP reference (supervised)']=m
    register('Weak MLP reference (supervised)','weak_classifier',m.predict(X[vi],verbose=0,batch_size=1024)[:,0],p,True,params=m.count_params())
    # Freeze winner BEFORE any forward-validation/test result is calculated.
    ranked=sorted([r for r in records if not r['supervised']],key=lambda r:(-r['calibration']['recall'],r['calibration']['flag_fraction_all_origins'],r['model_bytes']))
    win=ranked[0];save_json(P/'selection_frozen.json',{'winner':win,'ranking':[r['model'] for r in ranked],'forward_validation_used_for_selection':False,'test_used_for_selection':False})
    pd.DataFrame([{'model':r['model'],'supervised':r['supervised'],'parameters':r.get('params'),'bytes':r['model_bytes'],'cal_weak_recall':r['calibration']['recall'],'cal_weak_precision':r['calibration']['precision'],'cal_weak_f1':r['calibration']['f1'],'cal_quiet_flag_rate':r['calibration']['quiet_flag_rate'],'threshold':r['threshold']} for r in records]).to_csv(P/'candidates_calibration.csv',index=False)
    for r in records:r['forward_validation']=metric(scores[r['model']][evmask],r['threshold'],weak[vi][evmask],quiet[vi][evmask])
    save_json(P/'candidates_with_forward_validation.json',records)
    # Quantize ONLY the selected family after comparison. Robust has a C export.
    selected=O/'selected';selected.mkdir(exist_ok=True);kind=win['kind'];name=win['model']
    if kind=='reconstruction':
        path=selected/'anomaly_int8.tflite';convert(models[name],path,representative(X[part==0]))
        pred,info,quant=infer_file(path,X[vi]);vscore=((pred-X[vi])**2).mean(axis=1);threshold=threshold_budget(vscore[calmask],qc)
        picks=np.flatnonzero(calmask)[:20];scale,zp=info['output_quantization'];expected=np.clip(np.rint(pred[picks]/scale)+zp,-128,127).astype('int8');np.savez(selected/'anomaly_smoke_vectors.npz',input=quant(X[vi][picks]),output=expected,features=X[vi][picks])
    elif kind=='v1':
        path=selected/'anomaly_int8.tflite';shutil.copy2(old,path);shutil.copy2(R/'models/edge_candidate/anomaly_smoke_vectors.npz',selected/'anomaly_smoke_vectors.npz');info={'size_bytes':path.stat().st_size,'params':4484};vscore=scores[name];threshold=win['threshold']
    else:
        path=selected/'model.joblib';shutil.copy2(R/win['file'],path);vscore=scores[name];threshold=win['threshold'];info={'size_bytes':path.stat().st_size}
        if kind=='robust':
            b=loaders[name];cf=lambda a:','.join(repr(float(x))+'f' for x in a)
            (selected/'robust_config.h').write_text('#pragma once\nstatic const float aq_v2_med[60]={'+cf(b['median'])+'};\nstatic const float aq_v2_mad[60]={'+cf(b['mad_scale'])+'};\n#define AQ_V2_ROBUST_THRESHOLD '+repr(threshold)+'f\n')
    final_cal=metric(vscore[calmask],threshold,yc,qc);final_forward=metric(vscore[evmask],threshold,weak[vi][evmask],quiet[vi][evmask]);base=next(r for r in records if r['kind']=='v1')['forward_validation']
    guard=bool(final_forward['quiet_flag_rate']<=.02 and final_forward['recall']>base['recall'] and info['size_bytes']<=32768)
    # One locked benchmark evaluation of winner and matched-budget V1 baseline.
    te=part==2
    if kind=='reconstruction':pred,_,_=infer_file(path,X[te],bench=False);ts=((pred-X[te])**2).mean(axis=1)
    elif kind=='v1':pred,_,_=infer_file(path,X[te],bench=False);ts=((pred-X[te])**2).mean(axis=1)
    else:ts=run_score(loaders[name],X[te])
    oldpred,_,_=infer_file(old,X[te],bench=False);oldts=((oldpred-X[te])**2).mean(axis=1)
    comparison={'winner':name,'kind':kind,'threshold':threshold,'quantized_or_c':info,'calibration':final_cal,'forward_validation':final_forward,'forward_guard_passed':guard,'test_reused_benchmark':metric(ts,threshold,weak[te],quiet[te]),'v1_matched_cal_budget_test':metric(oldts,next(r for r in records if r['kind']=='v1')['threshold'],weak[te],quiet[te]),'v1_original_threshold_test':metric(oldts,json.loads((R/'models/edge_candidate/anomaly_config.json').read_text())['threshold'],weak[te],quiet[te]),'product_quality_accepted':False,'status':'experimental_selected_v2; no fresh verified event ground truth','elapsed_seconds':time.time()-start}
    save_json(P/'selected_result.json',comparison)
    cfg={'version':'0.2.0+dalton.proxy','selection_source':name,'kind':'reconstruction' if kind=='v1' else kind,'input_dim':60,'output_dim':60 if kind in ['v1','reconstruction'] else None,'feature_version':'ae-feat-1','threshold':threshold,'debounce_minutes':3,'forward_guard_passed':guard,'product_quality_accepted':False,'status':'experimental; do not claim verified event recall','source_model_sha256':sha(path)}
    save_json(selected/'anomaly_config.json',cfg);print('V2_SELECTED_RESULT',json.dumps(comparison),flush=True)
if __name__=='__main__':main()
