#include <stdint.h>
#include <stdlib.h>
#include <math.h>
#include "esp_log.h"
#include "esp_timer.h"
#include "esp_heap_caps.h"
#include "aq_infer.h"
#include "model_assets.h"
#include "model_config.h"
#include "aq_runtime.h"
#include "aq_alert_policy.h"
#include "aq_ai_levels.h"
#include "aq_score_calibration.h"
static const char *TAG="AI_E9";
static int cmp(const void *a,const void *b){int64_t x=*(const int64_t*)a,y=*(const int64_t*)b;return (x>y)-(x<y);}
static void run_model(const char *name,const uint8_t *blob,size_t size,const int8_t *gold_in,const int8_t *gold_out,size_t nin,size_t nout){
  int8_t output[60];static int64_t times[1000];
  size_t before=heap_caps_get_free_size(MALLOC_CAP_INTERNAL);int64_t start=esp_timer_get_time();
  int result=aq_model_load(blob,size);int64_t load_us=esp_timer_get_time()-start;
  if(result){ESP_LOGE(TAG,"%s load_failed=%d",name,result);return;}
  int max_error=0,argmax_mismatches=0;
  for(int k=0;k<20;k++){
    if(aq_model_invoke(gold_in+k*nin,nin,output,nout)){ESP_LOGE(TAG,"invoke failed");return;}
    size_t actual_top=0,expected_top=0;
    for(size_t j=0;j<nout;j++){
      int e=abs((int)output[j]-(int)gold_out[k*nout+j]);if(e>max_error)max_error=e;
      if(e>2)ESP_LOGW(TAG,"GOLDEN_DIFF model=%s vector=%d output=%u expected=%d actual=%d",name,k,(unsigned)j,(int)gold_out[k*nout+j],(int)output[j]);
      if(output[j]>output[actual_top])actual_top=j;
      if(gold_out[k*nout+j]>gold_out[k*nout+expected_top])expected_top=j;
    }
    if(nout==7&&actual_top!=expected_top)argmax_mismatches++;
  }
  for(int i=0;i<100;i++)aq_model_invoke(gold_in,nin,output,nout);
  for(int i=0;i<1000;i++){start=esp_timer_get_time();result=aq_model_invoke(gold_in,nin,output,nout);times[i]=esp_timer_get_time()-start;if(result)return;}
  qsort(times,1000,sizeof(times[0]),cmp);
  ESP_LOGI(TAG,"BENCH model=%s bytes=%u load_us=%lld n=1000 p50_us=%lld p95_us=%lld p99_us=%lld arena_used=%u arena_cap=%u internal_free_before=%u internal_free_after=%u internal_min_free=%u psram_free=%u smoke_max_lsb=%d smoke_argmax_mismatches=%d smoke_pass=%d",
    name,(unsigned)size,(long long)load_us,(long long)times[499],(long long)times[949],(long long)times[989],(unsigned)aq_model_arena_used(),(unsigned)aq_model_arena_capacity(),(unsigned)before,(unsigned)heap_caps_get_free_size(MALLOC_CAP_INTERNAL),(unsigned)heap_caps_get_minimum_free_size(MALLOC_CAP_INTERNAL),(unsigned)heap_caps_get_free_size(MALLOC_CAP_SPIRAM),max_error,argmax_mismatches,max_error<=2&&argmax_mismatches==0);
}
extern "C" void app_main(){
  ESP_LOGI(TAG,"Standalone model benchmark. Wi-Fi/TLS/OLED are not enabled in this test.");
  run_model("anomaly",anomaly_model,anomaly_model_len,anomaly_smoke_input,anomaly_smoke_output,60,ANOMALY_OUTPUT_DIM);
  run_model("rca",rca_model,rca_model_len,rca_smoke_input,rca_smoke_output,21,7);
  aq_models_t models={anomaly_model,rca_model,anomaly_model_len,rca_model_len,
    AQ_ANOMALY_RECONSTRUCTION!=0,ANOMALY_OUTPUT_DIM,AQ_ANOMALY_THRESHOLD,
    aq_rca_mean,aq_rca_std,AQ_SUPPORTED_CAUSE_MASK,0.6f};
  aq_ai_state_t state={0};aq_ai_result_t result;
  aq_alert_config_t cfg={{75,150,1500,35,2},5,10,100,1,.5,3,120000,180000};
  bool force_rca=aq_fast_check(golden_raw_ring[79],true,true,NAN,0,&cfg.high)!=0;
  int64_t start=esp_timer_get_time();int err=aq_ai_minute(golden_raw_ring,&models,&state,force_rca,&result);
  ESP_LOGI(TAG,"PIPELINE_REPLAY err=%d total_us=%lld score=%.7f ratio=%.4f cause=%d confidence=%.4f; recorded DALTON fixture, not live sensor data",
    err,(long long)(esp_timer_get_time()-start),result.score,result.score_ratio,result.cause_id,result.confidence);
  /* Integration fixture: even with a bad PMS frame and failed model,
     valid CO2/temperature channels must still raise their configured alerts. */
  aq_alert_state_t recorded_policy={};aq_alert_result_t recorded_alert;
  aq_alert_sample_t recorded_sample={{0},true,true,5000};
  for(int i=0;i<6;i++)recorded_sample.value[i]=golden_raw_ring[79][i];
  aq_alert_ai_t observed={true,result.model_ok&&err==0,result.is_anomaly,result.score_ratio,5000};
  aq_alert_step(&recorded_policy,&cfg,&recorded_sample,&observed,&recorded_alert);
  ESP_LOGI(TAG,"POLICY_RECORDED safety=%d context=%d degraded=%d; recorded fixture, not live data",recorded_alert.safety_alert,recorded_alert.context_warning,recorded_alert.ai_degraded);
  /* Demonstrate context-only levels with an UNAPPROVED fixture profile.
     UI may show notice; only independently validated config may request sound. */
  aq_ai_levels_config_t context_cfg={AQ_ANOMALY_THRESHOLD*.5f,AQ_ANOMALY_THRESHOLD,1,2,.8f,1,3,2,180000,120000,1,false};
  aq_ai_levels_state_t context_state={};aq_ai_levels_result_t context;
  aq_context_observation_t context_observation={true,result.model_ok&&err==0,result.energy_valid,result.score,result.positive_energy,5000};
  aq_ai_levels_step(&context_state,&context_cfg,&context_observation,5000,&context);
  ESP_LOGI(TAG,"CONTEXT_RECORDED level=%d source=%d notice=%d alarm_request=%d fallback=%d; fixture profile is NOT approved",context.level,context.source,context.notice,context.alarm_request,context.using_fallback);
  aq_score_calibration_t calibration={};float calibration_buffer[8]={0},calibration_scratch[8]={0};aq_calibration_proposal_t proposal;
  aq_score_calibration_observe(&calibration,calibration_buffer,8,result.score,5000,false,true,false);
  aq_score_calibration_propose(&calibration,calibration_buffer,calibration_scratch,8,6,.95f,.995f,.001f,1.f,&proposal);
  ESP_LOGI(TAG,"CALIBRATION_FIXTURE ready=%d approved=%d samples=%u; no normal period was approved, no profile applied",proposal.ready,proposal.approved,(unsigned)proposal.samples);
  aq_alert_state_t policy={};aq_alert_result_t alert;
  aq_alert_sample_t sample={{10,12,20,1800,38,50},false,true,5000};
  aq_alert_ai_t failed={true,false,false,0,5000};
  int policy_err=aq_alert_step(&policy,&cfg,&sample,&failed,&alert);
  ESP_LOGI(TAG,"POLICY_FIXTURE err=%d threshold_bits=%u faults=%u safety=%d ai_degraded=%d; synthetic fixture thresholds, not a health standard or live sensor test",policy_err,(unsigned)alert.threshold_bits,(unsigned)alert.sensor_fault_bits,alert.safety_alert,alert.ai_degraded);
}
