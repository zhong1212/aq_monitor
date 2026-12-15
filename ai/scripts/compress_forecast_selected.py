import os
os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL','2');os.environ.setdefault('OMP_NUM_THREADS','4')
import sys,json,time,subprocess,joblib
import numpy as np,pandas as pd
import lightgbm as lgb
from onnxmltools import convert_lightgbm
from onnxmltools.convert.common.data_types import FloatTensorType
from model_utils import R,save_json,sequence_onnx
E=R/'data/experiment';S=R/'models/stage1_candidates/forecast';O=R/'models/cloud_selected';O.mkdir(parents=True,exist_ok=True)
TARGETS=['pm25_d30','pm25_d60','co2_d30','co2_d60']
def main():
    sel=json.loads((R/'reports/forecast_selection.json').read_text());name=sel['winner'];records=json.loads((R/'reports/forecast_candidates.json').read_text());base=next(r for r in records if r['model']==name)
    d=np.load(E/'forecast.npz');X=d['X'];Y=d['Y'];part=d['part'];tr=part==0;va=part==1;te=part==2;clock=d['clock']
    rows=[];config={'teacher':name,'target_order':TARGETS,'feature_names':json.loads((E/'feature_names.json').read_text())['forecast'],'input_schema':'aq-v2','feature_version':'forecast-feat-1','test_used_for_compression_choice':False}
    def metrics(pred):return {'val_mae':dict(zip(TARGETS,np.abs(pred[va]-Y[va]).mean(axis=0).tolist())),'test_mae':dict(zip(TARGETS,np.abs(pred[te]-Y[te]).mean(axis=0).tolist()))}
    if name=='Persistence':config.update(kind='persistence',files=[],compression='No learned model beat baseline on validation; no compression is required.');pred=np.zeros_like(Y)
    elif name=='LightGBM':
        models=joblib.load(S/'lightgbm.joblib');gain=np.zeros(45)
        for m in models:
            g=m.booster_.feature_importance(importance_type='gain');gain+=g/max(g.sum(),1)
        order=np.argsort(-gain);k=np.searchsorted(np.cumsum(gain[order])/gain.sum(),.95)+1;features=np.sort(order[:k]);XS=X[:,features]
        new=[]
        for t in range(4):
            m=lgb.LGBMRegressor(objective='l1',num_leaves=15,learning_rate=.04,min_child_samples=50,n_estimators=1600,colsample_bytree=.9,subsample=.8,subsample_freq=1,reg_lambda=1,n_jobs=4,random_state=43,verbosity=-1)
            m.fit(XS[tr],Y[tr,t],eval_set=[(XS[va],Y[va,t])],callbacks=[lgb.early_stopping(70,verbose=False)]);new.append(m)
        chosen=[];pred=np.empty_like(Y)
        xval=XS[va]
        for t,m in enumerate(new):
            # Each tree is visited once. Summing disjoint raw-score chunks is
            # equivalent to repeatedly predicting all prefixes, without O(T^2).
            grid=[];mae=[];running=np.zeros(len(xval),dtype='float64');rounds=m.best_iteration_
            for start in range(0,rounds,10):
                count=min(10,rounds-start)
                running+=m.booster_.predict(xval,start_iteration=start,num_iteration=count,raw_score=True,num_threads=4)
                grid.append(start+count);mae.append(float(np.abs(running-Y[va,t]).mean()))
            check=m.predict(xval,num_iteration=rounds,num_threads=4)
            assert np.max(np.abs(check-running))<1e-6,'Tree-prefix accumulation parity failed'
            best=min(mae);n=next(n for n,e in zip(grid,mae) if e<=best*1.02);chosen.append(n);pred[:,t]=m.predict(XS,num_iteration=n)
            print('TREE_BUDGET',TARGETS[t],n,'/',rounds,flush=True)
        mm=metrics(pred);within=all(mm['val_mae'][t]<=base['val_mae'][t]*1.05 for t in TARGETS)
        original_bytes=base['model_bytes'];files=[]
        if within:
            for t,m,n in zip(TARGETS,new,chosen):
                boost=lgb.Booster(model_str=m.booster_.model_to_string(num_iteration=n));boost.save_model(str(O/(t+'.txt')));p=O/(t+'.onnx');p.write_bytes(convert_lightgbm(boost,initial_types=[('x',FloatTensorType([None,len(features)]))],target_opset=15).SerializeToString());files.append(p)
            if sum(p.stat().st_size for p in files)>=original_bytes:within=False
        if not within:
            features=np.arange(45);pred=np.column_stack([m.predict(X) for m in models]);files=[]
            for target in TARGETS:
                p=O/(target+'.onnx');p.write_bytes((S/(target+'.onnx')).read_bytes());files.append(p);(O/(target+'.txt')).write_bytes((S/(target+'.txt')).read_bytes())
        config.update(kind='lightgbm',features=features.tolist(),files=[p.name for p in files],compression_gate_passed=within,tree_budget=chosen if within else base.get('trees'),compression='gain selection, 15 leaves, validation tree budget; keep teacher if gate fails')
    elif name=='Ridge':
        p=O/'ridge.onnx';p.write_bytes((S/'ridge.onnx').read_bytes());pred=joblib.load(S/'ridge.joblib').predict(X);config.update(kind='ridge',features=list(range(45)),files=[p.name],compression='Already small. Retain coefficients; unnecessary quantization is not forced.')
    else:
        import tensorflow as tf
        tf.config.threading.set_intra_op_parallelism_threads(4);tf.config.threading.set_inter_op_parallelism_threads(1);tf.keras.utils.set_random_seed(43)
        sc=np.load(S/'sequence_scaler.npz');seq=d['seq'];seq[:,:,:3]=np.log1p(np.maximum(seq[:,:,:3],0));seq=(seq-sc['mean'])/sc['std'];ys=sc['target_scale']
        teacher=tf.keras.models.load_model(S/(name.lower()+'.keras'));tp=teacher.predict({'seq':seq,'clock':clock},batch_size=512,verbose=0)
        x=tf.keras.Input((60,6),name='seq');c=tf.keras.Input((2,),name='clock')
        if name=='GRU':z=tf.keras.layers.GRU(8,reset_after=True)(x)
        elif name=='LSTM':z=tf.keras.layers.LSTM(8)(x)
        else:z=tf.keras.layers.Conv1D(8,5,padding='same',activation='relu')(x);z=tf.keras.layers.Conv1D(8,5,padding='same',strides=2,activation='relu')(z);z=tf.keras.layers.GlobalAveragePooling1D()(z)
        z=tf.keras.layers.Concatenate()([z,c]);z=tf.keras.layers.Dense(8,activation='relu')(z);out=tf.keras.layers.Dense(4)(z);student=tf.keras.Model([x,c],out);student.compile(optimizer=tf.keras.optimizers.Adam(.002),loss='mse')
        targets=.5*(Y/ys)+.5*tp
        student.fit({'seq':seq[tr],'clock':clock[tr]},targets[tr],validation_data=({'seq':seq[va],'clock':clock[va]},targets[va]),epochs=25,batch_size=256,verbose=2,callbacks=[tf.keras.callbacks.EarlyStopping(patience=4,restore_best_weights=True)])
        pred=student.predict({'seq':seq,'clock':clock},batch_size=512,verbose=0)*ys;mm=metrics(pred);within=all(mm['val_mae'][t]<=base['val_mae'][t]*1.05 for t in TARGETS)
        p=O/'sequence.onnx'
        if within:sequence_onnx(student,name,p);student.save(O/'sequence_model.keras')
        else:p.write_bytes((S/(name.lower()+'.onnx')).read_bytes());pred=tp*ys;teacher.save(O/'sequence_model.keras')
        (O/'sequence_scaler.npz').write_bytes((S/'sequence_scaler.npz').read_bytes());config.update(kind='sequence',sequence_family=name,files=[p.name],compression_gate_passed=within,teacher_params=teacher.count_params(),student_params=student.count_params(),compression='8-unit student by knowledge distillation; keep teacher if per-target validation MAE grows >5%')
    result=metrics(pred);rows.append({'stage':'selected_teacher','model':name,**{'val_'+k:v for k,v in base['val_mae'].items()},**{'test_'+k:v for k,v in base['test_mae'].items()},'model_bytes':base['model_bytes']});rows.append({'stage':'deployment_candidate','model':name,**{'val_'+k:v for k,v in result['val_mae'].items()},**{'test_'+k:v for k,v in result['test_mae'].items()},'model_bytes':sum((O/p).stat().st_size for p in config['files'])})
    persistence=next(r for r in records if r['model']=='Persistence')
    config['per_target_policy']={t:('model' if name!='Persistence' and result['val_mae'][t]<persistence['val_mae'][t] else 'persistence') for t in TARGETS}
    config['test_baseline_guard']={t:result['test_mae'][t]<persistence['test_mae'][t] for t in TARGETS}
    config['metrics']=result;config['source_scope']='DALTON official Processed, per-site chronological holdout'
    save_json(O/'config.json',config);save_json(R/'reports/forecast_compression.json',{'config':config,'stages':rows});pd.DataFrame(rows).to_csv(R/'reports/forecast_compression.csv',index=False)
    print('CLOUD_SELECTED',json.dumps(config),flush=True)
if __name__=='__main__':main()
