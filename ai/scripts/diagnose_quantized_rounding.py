"""Reproduce RCA FC rounding differences without changing model weights.

Compares scalar single/double rounding against TF BUILTIN_REF intermediate
tensors for the saved 20 golden inputs. This is a numerical audit, not ML F1.
"""
import json
import math
import os
from pathlib import Path

os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL', '3')
os.environ.setdefault('TF_ENABLE_ONEDNN_OPTS', '0')
import numpy as np
import tensorflow as tf
from tensorflow.lite.python import schema_py_generated as schema

R = Path(__file__).resolve().parents[1]


def multiplier(scale):
    fraction, shift = math.frexp(scale)
    q = int(math.floor(fraction * (1 << 31) + .5))
    if q == 1 << 31:
        q //= 2
        shift += 1
    assert -31 <= shift <= 30
    return q, shift


def requantize(value, q, shift, single):
    if single:
        return (value * q + (1 << (30-shift))) >> (31-shift)
    value *= 1 << max(shift, 0)
    product = value * q
    adjusted = product + ((1 << 30) if product >= 0 else 1 - (1 << 30))
    high = (abs(adjusted) // (1 << 31)) * (1 if adjusted >= 0 else -1)
    right = max(-shift, 0)
    mask = (1 << right) - 1
    return (high >> right) + int((high & mask) > ((mask >> 1) + int(high < 0)))


def main():
    model_path = R/'models/edge_candidate/rca_int8.tflite'
    model = schema.Model.GetRootAsModel(model_path.read_bytes(),0)
    graph = model.Subgraphs(0)
    interpreter = tf.lite.Interpreter(model_path=str(model_path),num_threads=1,
        experimental_preserve_all_tensors=True,
        experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_REF)
    interpreter.allocate_tensors()
    details = {x['index']:x for x in interpreter.get_tensor_details()}
    inputs = np.load(R/'models/edge_candidate/rca_smoke_vectors.npz')['input']
    result = {'scope':'20 saved RCA golden inputs; FC intermediates, not medical accuracy',
              'single_rounding':[], 'double_rounding':[]}
    for single in [True,False]:
        rows = []
        for sample,x in enumerate(inputs):
            input_index = interpreter.get_input_details()[0]['index']
            interpreter.set_tensor(input_index,x.reshape(1,-1))
            interpreter.invoke()
            values = {input_index:x.astype(np.int64)}
            for layer in range(graph.OperatorsLength()):
                op = graph.Operators(layer)
                code = model.OperatorCodes(op.OpcodeIndex()).BuiltinCode()
                if code == schema.BuiltinOperator.SOFTMAX:
                    break
                assert code == schema.BuiltinOperator.FULLY_CONNECTED
                ix,iw,ib = [op.Inputs(i) for i in range(3)]
                iy = op.Outputs(0)
                qin,qw,qout = [details[index]['quantization_parameters'] for index in [ix,iw,iy]]
                assert np.all(qw['zero_points']==0)
                weights = interpreter.get_tensor(iw).astype(np.int64)
                bias = interpreter.get_tensor(ib).astype(np.int64)
                accum = weights @ (values[ix] - int(qin['zero_points'][0])) + bias
                opts = schema.FullyConnectedOptions()
                table = op.BuiltinOptions()
                opts.Init(table.Bytes,table.Pos)
                activation = opts.FusedActivationFunction()
                assert activation in [schema.ActivationFunctionType.NONE,schema.ActivationFunctionType.RELU]
                zero = int(qout['zero_points'][0])
                predicted = []
                for channel,acc in enumerate(accum):
                    scales = qw['scales']
                    weight_scale = float(scales[channel if len(scales)>1 else 0])
                    effective = float(qin['scales'][0])*weight_scale/float(qout['scales'][0])
                    q,shift = multiplier(effective)
                    value = requantize(int(acc),q,shift,single) + zero
                    low = zero if activation == schema.ActivationFunctionType.RELU else -128
                    predicted.append(min(127,max(low,value)))
                values[iy] = np.array(predicted,dtype=np.int64)
                expected = interpreter.get_tensor(iy).reshape(-1).astype(np.int64)
                error = int(np.max(np.abs(values[iy]-expected)))
                rows.append({'sample':sample,'FC_layer':layer,'max_lsb':error,
                             **({'expected':expected.tolist(),'emulated':predicted} if error or sample==12 else {})})
        key = 'single_rounding' if single else 'double_rounding'
        result[key] = {'max_FC_error_lsb':max(x['max_lsb'] for x in rows),
                       'mismatching_FC_outputs':sum(x['max_lsb']>0 for x in rows),'rows':rows}
    assert result['single_rounding']['max_FC_error_lsb']==0
    assert result['double_rounding']['mismatching_FC_outputs']>0
    dest = R/'reports/hardware'
    dest.mkdir(exist_ok=True)
    (dest/'rounding_diagnosis.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({k:{a:b for a,b in v.items() if a!='rows'} for k,v in result.items() if isinstance(v,dict)},indent=2))


if __name__=='__main__':
    main()
