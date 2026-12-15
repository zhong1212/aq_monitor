"""Toolchain parity tests on random inputs. NOT dataset/model-performance results."""
import os
os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL','2');os.environ.setdefault('OMP_NUM_THREADS','2')
import numpy as np,tensorflow as tf,onnxruntime as ort
from model_utils import R,sequence_onnx,dense_onnx,save_json
tf.config.threading.set_intra_op_parallelism_threads(2);tf.config.threading.set_inter_op_parallelism_threads(1)
O=R/'.cache/toolchain';O.mkdir(parents=True,exist_ok=True)
rng=np.random.default_rng(42);seq=rng.normal(size=(8,60,6)).astype('float32');clock=rng.normal(size=(8,2)).astype('float32');results=[]
for kind in ['GRU','LSTM','CNN1D']:
    x=tf.keras.Input((60,6),name='seq');c=tf.keras.Input((2,),name='clock')
    if kind=='GRU':z=tf.keras.layers.GRU(16,reset_after=True)(x)
    elif kind=='LSTM':z=tf.keras.layers.LSTM(16)(x)
    else:z=tf.keras.layers.Conv1D(16,5,padding='same',activation='relu')(x);z=tf.keras.layers.Conv1D(16,5,padding='same',strides=2,activation='relu')(z);z=tf.keras.layers.GlobalAveragePooling1D()(z)
    z=tf.keras.layers.Concatenate()([z,c]);z=tf.keras.layers.Dense(16,activation='relu')(z);z=tf.keras.layers.Dense(4)(z);m=tf.keras.Model([x,c],z)
    p=O/(kind+'.onnx');sequence_onnx(m,kind,p);a=m({'seq':seq,'clock':clock},training=False).numpy();b=ort.InferenceSession(str(p)).run(None,{'seq':seq,'clock':clock})[0]
    err=float(np.max(np.abs(a-b)));assert err<1e-5,(kind,err);results.append({'model':kind,'onnx_max_abs_error_random_input':err})
    print(kind,err,flush=True)
x=tf.keras.Input((60,),name='x');z=tf.keras.layers.Dense(32,activation='relu')(x);z=tf.keras.layers.Dense(8,activation='relu')(z);z=tf.keras.layers.Dense(32,activation='relu')(z);z=tf.keras.layers.Dense(60)(z);m=tf.keras.Model(x,z)
vectors=np.clip(rng.normal(size=(32,60)),-3,3).astype('float32')
cv=tf.lite.TFLiteConverter.from_keras_model(m);cv.optimizations=[tf.lite.Optimize.DEFAULT]
cv.representative_dataset=lambda:([v[None]] for v in vectors)
cv.target_spec.supported_ops=[tf.lite.OpsSet.TFLITE_BUILTINS_INT8];cv.inference_input_type=tf.int8;cv.inference_output_type=tf.int8
blob=cv.convert();(O/'random_student_int8.tflite').write_bytes(blob)
it=tf.lite.Interpreter(model_content=blob,num_threads=1);it.allocate_tensors();ins=it.get_input_details()[0];outs=it.get_output_details()[0]
assert ins['dtype']==np.int8 and outs['dtype']==np.int8
ops=[o['op_name'] for o in it._get_ops_details()];results.append({'model':'random AE toolchain only','tflite_bytes':len(blob),'input_dtype':str(ins['dtype']),'output_dtype':str(outs['dtype']),'ops':ops})
save_json(O/'smoke_results.json',results);print('TOOLCHAIN_OK',results,flush=True)
