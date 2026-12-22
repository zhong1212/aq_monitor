"""Stage 3. Run ONLY after inspecting stage-1 tables and stage-2 selections.

No family is forced to win. The selected teacher is compressed/distilled and
validated against its own uncompressed baseline before any ESP release is made.
"""
import os
os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL','2');os.environ.setdefault('OMP_NUM_THREADS','4')
import sys,json,time,joblib,gc,hashlib
from pathlib import Path
import numpy as np,pandas as pd,tensorflow as tf
from model_utils import R,save_json,dense_onnx,sha
from train_anomaly_candidates import quality
from bench_native import run_score
from diagnose_anomaly_quality import forward_validation_split, predict_residuals
tf.config.threading.set_intra_op_parallelism_threads(4);tf.config.threading.set_inter_op_parallelism_threads(1)
E=R/'data/experiment';O=R/'models/stage3_compression';O.mkdir(parents=True,exist_ok=True)
def net(sizes,softmax=False):
    x=tf.keras.Input((sizes[0],),name='x');z=x
    for n in sizes[1:-1]:z=tf.keras.layers.Dense(n,activation='relu')(z)
    z=tf.keras.layers.Dense(sizes[-1],activation='softmax' if softmax else None)(z)
    return tf.keras.Model(x,z)
def fit(m,x,y,vx,vy,epochs=30,loss='mse'):
    m.compile(optimizer=tf.keras.optimizers.Adam(.002),loss=loss)
    return m.fit(x,y,validation_data=(vx,vy),batch_size=256,epochs=epochs,verbose=2,callbacks=[tf.keras.callbacks.EarlyStopping(patience=4,restore_best_weights=True)])
def convert(m,path,cal=None):
    c=tf.lite.TFLiteConverter.from_keras_model(m)
    if cal is not None:
        c.optimizations=[tf.lite.Optimize.DEFAULT];c.representative_dataset=lambda:([v[None].astype('float32')] for v in cal)
        c.target_spec.supported_ops=[tf.lite.OpsSet.TFLITE_BUILTINS_INT8];c.inference_input_type=tf.int8;c.inference_output_type=tf.int8
    path.write_bytes(c.convert());return path
def representative(x,max_n=500):
    # Train-only examples, including each feature's observed extrema.
    indices=np.unique(np.r_[np.argmin(x,axis=0),np.argmax(x,axis=0),np.linspace(0,len(x)-1,max_n,dtype=int)])
    if len(indices)>max_n:
        extreme=np.unique(np.r_[np.argmin(x,axis=0),np.argmax(x,axis=0)])
        rest=np.setdiff1d(indices,extreme);indices=np.r_[extreme,rest[np.linspace(0,len(rest)-1,max_n-len(extreme),dtype=int)]]
    return x[np.sort(indices)]
def infer_file(path,X,bench=True):
    it=tf.lite.Interpreter(model_path=str(path),num_threads=1,experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_WITHOUT_DEFAULT_DELEGATES)
    it.allocate_tensors();a=it.get_input_details()[0];b=it.get_output_details()[0]
    def quant(x):
        if a['dtype']==np.int8:
            scale,zp=a['quantization'];return np.clip(np.rint(x/scale)+zp,-128,127).astype('int8')
        return x.astype('float32')
    def once(v):
        it.set_tensor(a['index'],quant(v[None]));it.invoke();out=it.get_tensor(b['index'])[0]
        if b['dtype']==np.int8:out=(out.astype('float32')-b['quantization'][1])*b['quantization'][0]
        return out
    out=np.array([once(v) for v in X],dtype='float32')
    times=[]
    if bench:
        for _ in range(100):once(X[0])
        for _ in range(1000):
            st=time.perf_counter_ns();once(X[0]);times.append((time.perf_counter_ns()-st)/1000)
    meta={'file':str(path.relative_to(R)),'sha256':sha(path),'size_bytes':path.stat().st_size,'input_shape':a['shape'].tolist(),'output_shape':b['shape'].tolist(),'input_dtype':str(a['dtype']),'output_dtype':str(b['dtype']),'input_quantization':list(a['quantization']),'output_quantization':list(b['quantization']),'ops':[x['op_name'] for x in it._get_ops_details()],'n_benchmark':len(times),'runtime':'TFLite host CPU without default delegates, not ESP32','p50_us':float(np.percentile(times,50)) if times else None,'p95_us':float(np.percentile(times,95)) if times else None,'p99_us':float(np.percentile(times,99)) if times else None}
    return out,meta,quant
def prune(m,keep=.6):
    layers=[l for l in m.layers if l.__class__.__name__=='Dense'];weights=[l.get_weights() for l in layers];sel=[]
    for i in range(len(layers)-1):
        score=np.linalg.norm(weights[i][0],axis=0)*np.linalg.norm(weights[i+1][0],axis=1)
        n=max(4,int(round(len(score)*keep)));sel.append(np.sort(np.argsort(score)[-n:]))
    sizes=[weights[0][0].shape[0]]+[len(v) for v in sel]+[weights[-1][0].shape[1]]
    result=net(sizes);previous=np.arange(sizes[0])
    for i,(layer,(w,b)) in enumerate(zip([l for l in result.layers if l.__class__.__name__=='Dense'],weights)):
        chosen=sel[i] if i<len(sel) else np.arange(w.shape[1]);layer.set_weights([w[np.ix_(previous,chosen)],b[chosen]]);previous=chosen
    return result,sizes
def main():
    for p in ['forecast_candidates.csv','anomaly_candidates.csv','anomaly_selection.json','rca_selection.json']:
        if not (R/'reports'/p).exists():raise RuntimeError('First complete and review the candidate tables: '+p)
    sel=json.loads((R/'reports/anomaly_selection.json').read_text());winner=sel['winner']
    records=json.loads((R/'reports/anomaly_candidates.json').read_text());teacher=next(r for r in records if r['model']==winner)
    print('COMPRESS SELECTED ANOMALY',winner,flush=True)
    d=np.load(E/'anomaly_rca.npz');X=d['AE'];part=d['part'];weak=d['weak'];quiet=d['normal'];tr=part==0;va=part==1;te=part==2
    baseline_f1=teacher['val']['f1'];rows=[];rng=np.random.default_rng(43)
    normal_idx=np.load(R/'models/stage1_candidates/anomaly/normal_train_indices.npy');xt=X[normal_idx]
    vi=np.flatnonzero(va&(weak==0)&(d['train_eligible']>0))[:4000];vx=X[vi]
    if len(vx)==0:vx=X[va][:1000]
    cal=representative(X[tr])
    mode='reconstruction' if winner=='Autoencoder MLP' else 'distilled_score'
    def evaluate(name,m,calibration=None):
        p=O/(name+'.tflite');convert(m,p,calibration)
        pred,meta,q=infer_file(p,X)
        score=np.mean((pred-X)**2,axis=1) if mode=='reconstruction' else pred[:,0]
        reference=score[va&(quiet>0)]
        if len(reference)<50:reference=score[va&(weak==0)]
        thr=float(np.quantile(reference,.995));v=quality(score,thr,weak,quiet,va);t=quality(score,thr,weak,quiet,te)
        r={'stage':name,'teacher':winner,'mode':mode,'params':m.count_params(),'val':v,'test':t,'threshold':thr,**meta}
        rows.append(r);save_json(R/'reports/anomaly_compression.json',rows);print('COMPRESSION_RESULT',json.dumps(r),flush=True)
        return r,score,pred,q
    if mode=='reconstruction':
        m=tf.keras.models.load_model(R/'models/stage1_candidates/anomaly/autoencoder.keras')
        evaluate('s0_teacher_fp32',m)
        pm=m
        for i in range(3):pm,sizes=prune(pm);fit(pm,xt,xt,vx,vx,epochs=8)
        evaluate('s1_pruned_fp32',pm)
        tf.keras.utils.set_random_seed(43);scratch=net([60,32,8,32,60]);fit(scratch,xt,xt,vx,vx,epochs=30);evaluate('s2_student_scratch_fp32',scratch)
        tf.keras.utils.set_random_seed(43);student=net([60,32,8,32,60])
        ty=.5*xt+.5*pm.predict(xt,verbose=0);vy=.5*vx+.5*pm.predict(vx,verbose=0)
        fit(student,xt,ty,vx,vy,epochs=30);evaluate('s3_student_kd_fp32',student)
        final,score,pred,q=evaluate('s4_student_kd_int8',student,cal)
        student.save(O/'anomaly_student.keras')
    else:
        # Distillation works with the actual selected family, not a preselected AE.
        p=R/teacher['file']
        if p.suffix=='.joblib':ts=run_score(joblib.load(p),X)
        else:raise RuntimeError('Unsupported selected teacher artifact '+str(p))
        center=teacher['threshold'];spread=max(float(np.std(ts[normal_idx])),1e-6)
        target=(1/(1+np.exp(-np.clip((ts-center)/spread,-20,20)))).astype('float32')[:,None]
        # Dense output is linear and matches a bounded teacher score; threshold recalibrates below.
        tf.keras.utils.set_random_seed(43);student=net([60,32,8,1]);fit(student,X[tr],target[tr],X[va],target[va],epochs=30)
        evaluate('s1_distilled_score_fp32',student)
        final,score,pred,q=evaluate('s2_distilled_score_int8',student,cal)
        student.save(O/'anomaly_student.keras')
    passed=final['size_bytes']<=32768 and final['val']['f1'] is not None and final['val']['f1']>=baseline_f1-.02
    # Keep the deployment calibration on the early validation windows used in the replay study.
    vi=np.flatnonzero(va)
    origins=pd.read_csv(E/'origins.csv.gz',usecols=['site','ts']).iloc[vi]
    calibration,_,_=forward_validation_split(origins)
    quiet_calibration=vi[calibration&(quiet[vi]>0)]
    if quiet_calibration.size<50:
        raise ValueError('At least 50 quiet calibration windows are required for P97')
    deployment_reference=score[quiet_calibration]
    if mode=='reconstruction':
        deployment_reference=predict_residuals(R/final['file'],X[quiet_calibration]).mean(axis=1)
    deployment_threshold=float(np.quantile(deployment_reference,.97))
    deploy=R/'models/edge_candidate';deploy.mkdir(parents=True,exist_ok=True)
    (deploy/'anomaly_int8.tflite').write_bytes((R/final['file']).read_bytes())
    config={'version':'0.1.1+dalton.p97','selection_source':winner,'kind':mode,'input_dim':60,'output_dim':int(pred.shape[1]),'feature_version':'ae-feat-1','threshold':deployment_threshold,'threshold_quantile':.97,'threshold_source':'DALTON quiet calibration windows','cadence_seconds':5,'debounce_minutes':3,'feature_vars':['pm1','pm25','pm10','co2','temp','rh'],'scale':[.35,.35,.35,120,.8,4.0],'input_quantization':final['input_quantization'],'output_quantization':final['output_quantization'],'validation_compression_gate_passed':passed,'validation_f1_drop':baseline_f1-final['val']['f1'],'max_allowed_f1_drop':.02,'status':'ready_for_device_measurement' if passed else 'experimental_compression_failed_validation_gate','esp32_benchmark':'not measured','training_label_scope':'weak activity anchors and quiet references'}
    save_json(deploy/'anomaly_config.json',config)
    picks=np.flatnonzero(va)[:20];inputs=q(X[picks]);out_scale,out_zp=final['output_quantization'];expected=np.clip(np.rint(pred[picks]/out_scale)+out_zp,-128,127).astype('int8')
    np.savez(deploy/'anomaly_smoke_vectors.npz',input=inputs,output=expected,features=X[picks])
    save_json(R/'reports/compression_selection.json',{'teacher':winner,'candidate':final['stage'],'passed':passed,'criterion':'INT8 <=32KiB and validation weak F1 drop <=0.02','test_used_for_selection':False,'requires_actual_device_benchmark':True})
    pd.DataFrame([{'stage':r['stage'],'KiB':r['size_bytes']/1024,'params':r['params'],'val_weak_F1':r['val']['f1'],'test_weak_F1':r['test']['f1'],'p50_host_us':r['p50_us'],'p95_host_us':r['p95_us']} for r in rows]).to_csv(R/'reports/anomaly_compression.csv',index=False)
    # RCA student is trained AFTER choosing the cloud teacher in its comparison table.
    rsel=json.loads((R/'reports/rca_selection.json').read_text());rteacher=rsel['winner'];rc=d['RC'];yc=d['cause'];active=rsel['active_class_ids']
    if rteacher=='Rules':
        from train_rca_candidates import rules
        target=np.eye(7,dtype='float32')[rules(rc)]
    else:
        bundle=joblib.load(R/'models/stage1_candidates/rca'/f'{rteacher.lower()}.joblib');pr=bundle['model'].predict_proba(rc)
        target=np.zeros((len(rc),7),dtype='float32');target[:,active]=pr
    mean=rc[tr].mean(axis=0);std=rc[tr].std(axis=0).clip(1e-3);nr=np.clip((rc-mean)/std,-8,8)
    student=net([21,16,7],True);fit(student,nr[tr],target[tr],nr[va],target[va],epochs=35,loss='categorical_crossentropy')
    student.save(O/'rca_student.keras');p=deploy/'rca_int8.tflite';convert(student,p,representative(nr[tr]))
    pr,meta,q=infer_file(p,nr)
    from sklearn.metrics import f1_score
    rmetrics={'teacher':rteacher,'params':student.count_params(),'architecture':[21,16,7],'supported_classes':active,'unsupported_classes':rsel['unsupported_classes'],'feature_mean':mean.tolist(),'feature_std':std.tolist(),'feature_clip':[-8,8],'val_macro_f1_weak':float(f1_score(yc[va&np.isin(yc,active)],pr[va&np.isin(yc,active)].argmax(axis=1),labels=active,average='macro',zero_division=0)),'test_macro_f1_weak':float(f1_score(yc[te&np.isin(yc,active)],pr[te&np.isin(yc,active)].argmax(axis=1),labels=active,average='macro',zero_division=0)),**meta,'confidence_kind':'uncalibrated_model_probability','status':'experimental, missing labels remain unsupported'}
    save_json(deploy/'rca_config.json',rmetrics);save_json(R/'reports/rca_distillation.json',rmetrics)
    picks=np.flatnonzero(va)[:20];inputs=q(nr[picks]);sc,zp=meta['output_quantization'];expected=np.clip(np.rint(pr[picks]/sc)+zp,-128,127).astype('int8');np.savez(deploy/'rca_smoke_vectors.npz',input=inputs,output=expected,raw_features=rc[picks])
if __name__=='__main__':main()
