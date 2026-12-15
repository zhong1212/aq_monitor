#include "aq_alert_policy.h"
#include <math.h>
#include <string.h>
void aq_alert_reset(aq_alert_state_t *s){if(s)memset(s,0,sizeof(*s));}
static bool ok_cfg(const aq_alert_config_t *c){
  if(!c||!c->clear_samples||!c->max_rise_gap_ms||!c->ai_timeout_ms)return false;
  const float h[]={c->high.pm25_high,c->high.pm10_high,c->high.co2_high,c->high.temp_high,c->high.temp_rise_per_min};
  const float d[]={c->pm25_hysteresis,c->pm10_hysteresis,c->co2_hysteresis,c->temp_hysteresis,c->rise_hysteresis};
  for(int i=0;i<5;i++)if(!isfinite(h[i])||!isfinite(d[i])||d[i]<0)return false;
  return true;
}
int aq_alert_step(aq_alert_state_t *s,const aq_alert_config_t *c,const aq_alert_sample_t *x,const aq_alert_ai_t *ai,aq_alert_result_t *o){
  if(!s||!x||!o||!ok_cfg(c))return -1;
  memset(o,0,sizeof(*o));
  if(!x->pms_ok||!isfinite(x->value[0])||!isfinite(x->value[1])||!isfinite(x->value[2]))o->sensor_fault_bits|=AQ_FAULT_PMS;
  if(!x->scd_ok||!isfinite(x->value[3])||!isfinite(x->value[4])||!isfinite(x->value[5]))o->sensor_fault_bits|=AQ_FAULT_SCD;
  bool time_ok=!s->have_time||x->monotonic_ms>s->previous_ms;
  if(!time_ok)o->sensor_fault_bits|=AQ_FAULT_CLOCK;
  uint64_t dt=s->have_time&&time_ok?x->monotonic_ms-s->previous_ms:0;
  bool temp_ok=x->scd_ok&&isfinite(x->value[4]);
  bool rise_ok=temp_ok&&s->previous_temp_valid&&dt>0&&dt<=c->max_rise_gap_ms;
  float rise=rise_ok?(x->value[4]-s->previous_temp)*60000.f/(float)dt:0;
  const bool valid[]={x->pms_ok&&isfinite(x->value[1]),x->pms_ok&&isfinite(x->value[2]),x->scd_ok&&isfinite(x->value[3]),temp_ok,rise_ok};
  const float value[]={x->value[1],x->value[2],x->value[3],x->value[4],rise};
  const float high[]={c->high.pm25_high,c->high.pm10_high,c->high.co2_high,c->high.temp_high,c->high.temp_rise_per_min};
  const float margin[]={c->pm25_hysteresis,c->pm10_hysteresis,c->co2_hysteresis,c->temp_hysteresis,c->rise_hysteresis};
  for(int i=0;i<5;i++){
    uint32_t bit=1u<<i;
    if(!time_ok){s->clear_count[i]=0;if(valid[i]&&value[i]>=high[i])s->latched|=bit;continue;}
    if(!valid[i]){s->clear_count[i]=0;continue;}
    if(value[i]>=high[i]){s->latched|=bit;s->clear_count[i]=0;}
    else if(value[i]<high[i]-margin[i]){
      if(s->clear_count[i]<c->clear_samples)s->clear_count[i]++;
      if(s->clear_count[i]>=c->clear_samples)s->latched&=~bit;
    }else s->clear_count[i]=0;
  }
  if(time_ok&&ai&&ai->updated&&ai->source_monotonic_ms<=x->monotonic_ms&&x->monotonic_ms-ai->source_monotonic_ms<=c->ai_timeout_ms&&(!s->have_ai||ai->source_monotonic_ms>=s->ai_ms)){
    s->have_ai=true;s->ai_ms=ai->source_monotonic_ms;
    s->ai_ok=ai->model_ok&&isfinite(ai->score_ratio)&&ai->score_ratio>=0;
    s->ai_warning=s->ai_ok&&ai->anomaly_after_debounce;s->ai_ratio=s->ai_ok?ai->score_ratio:0;
  }
  bool fresh=s->have_ai&&time_ok&&x->monotonic_ms>=s->ai_ms&&x->monotonic_ms-s->ai_ms<=c->ai_timeout_ms;
  o->threshold_bits=s->latched;o->safety_alert=s->latched!=0;
  o->context_warning=fresh&&s->ai_ok&&s->ai_warning;o->alert_active=o->safety_alert||o->context_warning;
  o->ai_degraded=!(fresh&&s->ai_ok);o->ai_score_ratio=fresh&&s->ai_ok?s->ai_ratio:0;
  if(time_ok){s->previous_ms=x->monotonic_ms;s->have_time=true;s->previous_temp=temp_ok?x->value[4]:0;s->previous_temp_valid=temp_ok;}
  return 0;
}
