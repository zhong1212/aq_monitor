#include "aq_alert_policy.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
/* Functional fixture thresholds only, never a recommendation or standard. */
static const aq_alert_config_t cfg={{75,150,1500,35,2},5,10,100,1,.5,3,120000,180000};
static aq_alert_sample_t normal_sample(uint64_t t){aq_alert_sample_t x={{10,12,20,500,25,50},true,true,t};return x;}
static int step(aq_alert_state_t *s,aq_alert_sample_t *x,aq_alert_ai_t *ai,aq_alert_result_t *o){return aq_alert_step(s,&cfg,x,ai,o);}
int main(void){
  aq_alert_state_t s;aq_alert_result_t o;aq_alert_ai_t no={0};aq_alert_sample_t x;
  aq_alert_reset(&s);x=normal_sample(5000);assert(step(&s,&x,&no,&o)==0);assert(!o.alert_active&&o.ai_degraded);
  aq_alert_reset(&s);x=normal_sample(5000);x.value[1]=100;assert(!step(&s,&x,&no,&o));assert(o.threshold_bits&AQ_PM25);
  aq_alert_reset(&s);x=normal_sample(5000);x.value[3]=1800;assert(!step(&s,&x,&no,&o));assert(o.threshold_bits&AQ_CO2);
  aq_alert_reset(&s);x=normal_sample(5000);x.value[4]=38;assert(!step(&s,&x,&no,&o));assert(o.threshold_bits&AQ_TEMP);
  aq_alert_reset(&s);x=normal_sample(5000);assert(!step(&s,&x,&no,&o));x.monotonic_ms=10000;x.value[4]=26;assert(!step(&s,&x,&no,&o));assert(o.threshold_bits&AQ_TEMP_RISE);
  aq_alert_reset(&s);x=normal_sample(5000);x.pms_ok=false;x.value[1]=NAN;x.value[3]=1800;x.value[4]=38;aq_alert_ai_t broken={true,false,false,0};assert(!step(&s,&x,&broken,&o));assert((o.threshold_bits&(AQ_CO2|AQ_TEMP))==(AQ_CO2|AQ_TEMP)&&o.ai_degraded&&(o.sensor_fault_bits&AQ_FAULT_PMS));
  aq_alert_reset(&s);x=normal_sample(5000);x.value[3]=1800;assert(!step(&s,&x,&no,&o));x.value[3]=1490;
  for(int i=0;i<5;i++){x.monotonic_ms+=5000;assert(!step(&s,&x,&no,&o));assert(o.threshold_bits&AQ_CO2);}
  x.value[3]=1300;for(int i=0;i<2;i++){x.monotonic_ms+=5000;assert(!step(&s,&x,&no,&o));assert(o.threshold_bits&AQ_CO2);}x.monotonic_ms+=5000;assert(!step(&s,&x,&no,&o));assert(!(o.threshold_bits&AQ_CO2));
  aq_alert_reset(&s);x=normal_sample(5000);x.value[1]=100;assert(!step(&s,&x,&no,&o));x.value[1]=NAN;x.pms_ok=false;
  for(int i=0;i<4;i++){x.monotonic_ms+=5000;assert(!step(&s,&x,&no,&o));assert(o.threshold_bits&AQ_PM25);}
  aq_alert_reset(&s);x=normal_sample(5000);x.value[3]=1800;assert(!step(&s,&x,&no,&o));x.value[3]=500;
  for(int i=0;i<4;i++){assert(!step(&s,&x,&no,&o));assert((o.sensor_fault_bits&AQ_FAULT_CLOCK)&&(o.threshold_bits&AQ_CO2));}
  aq_alert_reset(&s);x=normal_sample(5000);assert(!step(&s,&x,&no,&o));x.monotonic_ms=500000;x.value[4]=30;assert(!step(&s,&x,&no,&o));assert(!(o.threshold_bits&AQ_TEMP_RISE));
  aq_alert_reset(&s);x=normal_sample(5000);aq_alert_ai_t advisory={true,true,true,2};assert(!step(&s,&x,&advisory,&o));assert(o.context_warning&&o.alert_active&&!o.safety_alert&&!o.ai_degraded);
  x.monotonic_ms=200000;x.value[3]=1800;assert(!step(&s,&x,&no,&o));assert(!o.context_warning&&o.ai_degraded&&o.safety_alert);
  aq_alert_reset(&s);x=normal_sample(5000);x.value[3]=NAN;x.value[4]=38;assert(!step(&s,&x,&no,&o));assert((o.sensor_fault_bits&AQ_FAULT_SCD)&&(o.threshold_bits&AQ_TEMP));
  aq_alert_reset(&s);x=normal_sample(5000);x.value[3]=1800;aq_alert_ai_t invalid={true,true,true,NAN};assert(!step(&s,&x,&invalid,&o));assert(o.ai_degraded&&!o.context_warning&&o.safety_alert);
  aq_alert_reset(&s);x=normal_sample(300000);advisory.source_monotonic_ms=5000;assert(!step(&s,&x,&advisory,&o));assert(!o.context_warning&&o.ai_degraded);
  aq_alert_reset(&s);x=normal_sample(5000);advisory.source_monotonic_ms=6000;assert(!step(&s,&x,&advisory,&o));assert(!o.context_warning&&o.ai_degraded);
  aq_alert_reset(&s);x=normal_sample(5000);advisory.source_monotonic_ms=UINT64_C(1000000000000);assert(!step(&s,&x,&advisory,&o));assert(o.ai_degraded);x.monotonic_ms=10000;advisory.source_monotonic_ms=10000;assert(!step(&s,&x,&advisory,&o));assert(o.context_warning&&!o.ai_degraded);
  puts("{\"passed\":true,\"functional_cases\":18,\"scope\":\"host compiled C policy; fixture thresholds, not model accuracy or on-chip measurement\"}");return 0;
}
