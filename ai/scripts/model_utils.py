import json,time,hashlib,os,threading
from pathlib import Path
import numpy as np
import onnx
from onnx import helper as H,numpy_helper as N,TensorProto as T
R=Path(__file__).resolve().parents[1]
def save_json(path,data):
    Path(path).parent.mkdir(parents=True,exist_ok=True)
    Path(path).write_text(json.dumps(data,indent=2,ensure_ascii=False,default=lambda x:x.item() if isinstance(x,np.generic) else str(x)),encoding='utf-8')
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save_onnx(nodes,inputs,outputs,initializers,path,opset=17):
    graph=H.make_graph(nodes,'AI_E9',inputs,outputs,initializer=initializers)
    m=H.make_model(graph,opset_imports=[H.make_opsetid('',opset)],producer_name='AI_E9 DALTON experiment')
    m.ir_version=9
    onnx.checker.check_model(m);onnx.save(m,str(path))
def dense_onnx(model,path,input_dim=60):
    ns=[];ws=[];prev='x';count=0
    for layer in model.layers:
        if layer.__class__.__name__!='Dense':continue
        w,b=layer.get_weights();a=f'd{count}';ws.extend([N.from_array(w.astype('float32'),a+'w'),N.from_array(b.astype('float32'),a+'b')])
        ns.extend([H.make_node('MatMul',[prev,a+'w'],[a+'m']),H.make_node('Add',[a+'m',a+'b'],[a+'a'])])
        activation=layer.activation.__name__
        if activation=='relu':ns.append(H.make_node('Relu',[a+'a'],[a+'o']));prev=a+'o'
        elif activation=='softmax':ns.append(H.make_node('Softmax',[a+'a'],[a+'o'],axis=-1));prev=a+'o'
        elif activation=='sigmoid':ns.append(H.make_node('Sigmoid',[a+'a'],[a+'o']));prev=a+'o'
        else:prev=a+'a'
        count+=1
    ns.append(H.make_node('Identity',[prev],['y']))
    save_onnx(ns,[H.make_tensor_value_info('x',T.FLOAT,[None,input_dim])],[H.make_tensor_value_info('y',T.FLOAT,[None,int(model.output_shape[-1])])],ws,path)
def sequence_onnx(model,kind,path):
    ns=[];ws=[];prev='seq';lstm=kind=='LSTM';rnn=kind in ['GRU','LSTM']
    ws.append(N.from_array(np.array([1,0,2],np.int64),'perm_dummy')) if False else None
    ns.append(H.make_node('Transpose',['seq'],['time_seq'],perm=[1,0,2]))
    if rnn:
        layer=next(l for l in model.layers if l.__class__.__name__==kind)
        w,r,b=layer.get_weights();h=int(layer.units)
        if lstm:
            order=np.r_[np.arange(h),np.arange(3*h,4*h),np.arange(h,2*h),np.arange(2*h,3*h)]
            w=w[:,order];r=r[:,order];b=b[order];bias=np.r_[b,np.zeros_like(b)]
        else:bias=b.reshape(-1)
        ws.extend([N.from_array(w.T[None].astype('float32'),'W'),N.from_array(r.T[None].astype('float32'),'R'),N.from_array(bias[None].astype('float32'),'B'),N.from_array(np.array([0],np.int64),'axis0')])
        attrs={'hidden_size':h}
        if not lstm:attrs['linear_before_reset']=1
        ns.append(H.make_node(kind,['time_seq','W','R','B'],['rnn_Y','rnn_H']+(['rnn_C'] if lstm else []),**attrs))
        ns.append(H.make_node('Squeeze',['rnn_H','axis0'],['encoded']));prev='encoded'
    else:
        ns.append(H.make_node('Transpose',['seq'],['channels'],perm=[0,2,1]));prev='channels'
        for i,l in enumerate(l for l in model.layers if l.__class__.__name__=='Conv1D'):
            w,b=l.get_weights();ws.extend([N.from_array(w.transpose(2,1,0).astype('float32'),f'cw{i}'),N.from_array(b.astype('float32'),f'cb{i}')])
            ns.append(H.make_node('Conv',[prev,f'cw{i}',f'cb{i}'],[f'conv{i}'],auto_pad='SAME_UPPER',strides=list(l.strides)))
            ns.append(H.make_node('Relu',[f'conv{i}'],[f'conv{i}_r']));prev=f'conv{i}_r'
        ws.append(N.from_array(np.array([2],np.int64),'axis2'))
        ns.extend([H.make_node('GlobalAveragePool',[prev],['pool']),H.make_node('Squeeze',['pool','axis2'],['encoded'])]);prev='encoded'
    ns.append(H.make_node('Concat',[prev,'clock'],['concat'],axis=1));prev='concat'
    for i,l in enumerate(l for l in model.layers if l.__class__.__name__=='Dense'):
        w,b=l.get_weights();ws.extend([N.from_array(w.astype('float32'),f'w{i}'),N.from_array(b.astype('float32'),f'b{i}')])
        ns.extend([H.make_node('MatMul',[prev,f'w{i}'],[f'm{i}']),H.make_node('Add',[f'm{i}',f'b{i}'],[f'a{i}'])]);prev=f'a{i}'
        if l.activation.__name__=='relu':ns.append(H.make_node('Relu',[prev],[f'relu{i}']));prev=f'relu{i}'
    ns.append(H.make_node('Identity',[prev],['y']))
    save_onnx(ns,[H.make_tensor_value_info('seq',T.FLOAT,[None,60,6]),H.make_tensor_value_info('clock',T.FLOAT,[None,2])],[H.make_tensor_value_info('y',T.FLOAT,[None,4])],ws,path)
def bench_onnx(paths,feeds,n=1000):
    import onnxruntime as ort,psutil
    so=ort.SessionOptions();so.intra_op_num_threads=1;so.inter_op_num_threads=1
    process=psutil.Process();baseline=process.memory_info().rss
    sessions=[ort.InferenceSession(str(p),sess_options=so,providers=['CPUExecutionProvider']) for p in paths]
    peak=process.memory_info().rss
    for _ in range(100):
        for s,f in zip(sessions,feeds):s.run(None,f)
    ts=[]
    for i in range(n):
        st=time.perf_counter_ns()
        for s,f in zip(sessions,feeds):s.run(None,f)
        ts.append((time.perf_counter_ns()-st)/1000)
        if i%50==0:peak=max(peak,process.memory_info().rss)
    return {'n':n,'warmup':100,'p50_us':float(np.percentile(ts,50)),'p95_us':float(np.percentile(ts,95)),'p99_us':float(np.percentile(ts,99)),'process_rss_before_load_bytes':baseline,'process_rss_after_load_bytes':peak,'load_rss_delta_bytes':max(0,peak-baseline),'provider':'CPUExecutionProvider','threads':1,'hardware':'local x86 Windows laptop, not ESP32','model_bytes':sum(Path(p).stat().st_size for p in paths)}
