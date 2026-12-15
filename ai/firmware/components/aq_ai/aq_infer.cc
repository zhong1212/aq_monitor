#include "aq_infer.h"
#include <cmath>
#include <new>
#include <string.h>
#include "flatbuffers/verifier.h"
#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/micro/micro_mutable_op_resolver.h"
#include "tensorflow/lite/micro/schema/schema_generated.h"
namespace {
alignas(16) static uint8_t arena[64*1024];
alignas(tflite::MicroInterpreter) static uint8_t storage[sizeof(tflite::MicroInterpreter)];
static tflite::MicroInterpreter *engine=nullptr;
static tflite::MicroMutableOpResolver<8> resolver;
static bool initialized=false;
static TfLiteTensor *in=nullptr,*out=nullptr;
}
extern "C" int aq_model_load(const uint8_t *data,size_t size){
  if(!data||size<16)return -1;
  flatbuffers::Verifier verifier(data,size);
  if(!tflite::VerifyModelBuffer(verifier))return -2;
  auto model=tflite::GetModel(data);
  if(model->version()!=TFLITE_SCHEMA_VERSION)return -3;
  const auto graphs=model->subgraphs();
  if(!graphs||graphs->size()!=1)return -6;
  const auto graph=graphs->Get(0);
  if(!graph->inputs()||!graph->outputs()||graph->inputs()->size()!=1||graph->outputs()->size()!=1)return -6;
  if(engine){engine->~MicroInterpreter();engine=nullptr;in=out=nullptr;}
  if(!initialized){
    resolver.AddFullyConnected();resolver.AddRelu();resolver.AddSoftmax();
    resolver.AddLogistic();resolver.AddReshape();resolver.AddQuantize();resolver.AddDequantize();
    initialized=true;
  }
  engine=new(storage)tflite::MicroInterpreter(model,resolver,arena,sizeof(arena));
  if(engine->AllocateTensors()!=kTfLiteOk){engine->~MicroInterpreter();engine=nullptr;return -4;}
  in=engine->input(0);out=engine->output(0);
  bool shape_ok=in->dims&&out->dims&&in->dims->size==2&&out->dims->size==2&&in->dims->data[0]==1&&out->dims->data[0]==1;
  bool count_ok=(in->bytes==60&&(out->bytes==60||out->bytes==1))||(in->bytes==21&&out->bytes==7);
  bool quant_ok=std::isfinite(in->params.scale)&&std::isfinite(out->params.scale)&&in->params.scale>0&&out->params.scale>0&&in->params.zero_point>=-128&&in->params.zero_point<=127&&out->params.zero_point>=-128&&out->params.zero_point<=127;
  if(in->type!=kTfLiteInt8||out->type!=kTfLiteInt8||!shape_ok||!count_ok||!quant_ok){engine->~MicroInterpreter();engine=nullptr;in=out=nullptr;return -5;}
  return 0;
}
extern "C" int aq_model_invoke(const int8_t *x,size_t n,int8_t *y,size_t m){
  if(!engine||!in||!out||n!=in->bytes||m!=out->bytes)return -1;
  memcpy(in->data.int8,x,n);
  if(engine->Invoke()!=kTfLiteOk)return -2;
  memcpy(y,out->data.int8,m);return 0;
}
extern "C" int aq_model_quantize_input(const float *x,size_t n,int8_t *y){
  if(!in||n!=in->bytes)return -1;
  for(size_t i=0;i<n;i++){if(!std::isfinite(x[i]))return -2;long q=std::lrintf(x[i]/in->params.scale)+in->params.zero_point;y[i]=(int8_t)(q<-128?-128:q>127?127:q);}
  return 0;
}
extern "C" float aq_model_output_scale(){return out?out->params.scale:0;}
extern "C" int aq_model_output_zero(){return out?out->params.zero_point:0;}
extern "C" size_t aq_model_arena_used(){return engine?engine->arena_used_bytes():0;}
extern "C" size_t aq_model_arena_capacity(){return sizeof(arena);}
