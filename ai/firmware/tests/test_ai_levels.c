#include "aq_ai_levels.h"
#include "aq_score_calibration.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
static aq_ai_levels_config_t cfg={1,2,1,2,.8f,1,3,2,180000,120000,1,false};
static void tick(aq_ai_levels_state_t*s,aq_context_observation_t*x,aq_ai_levels_result_t*o,uint64_t t,float a){x->updated=true;x->source_ms=t;x->ae_score=a;assert(!aq_ai_levels_step(s,&cfg,x,t,o));}
int main(void){
  aq_ai_levels_state_t s={0};aq_ai_levels_result_t o;aq_context_observation_t x={true,true,true,0,0,0};
  tick(&s,&x,&o,0,.5);assert(!o.notice&&!o.alarm_request);
  tick(&s,&x,&o,60000,1.5);assert(o.notice&&o.level==AQ_CONTEXT_NOTICE&&!o.alarm_request);
  tick(&s,&x,&o,120000,3);tick(&s,&x,&o,180000,3);tick(&s,&x,&o,240000,3);assert(o.level==AQ_CONTEXT_HIGH&&!o.alarm_request);
  cfg.generation++;cfg.alarm_profile_approved=true;tick(&s,&x,&o,300000,3);assert(o.level<AQ_CONTEXT_HIGH);tick(&s,&x,&o,360000,3);tick(&s,&x,&o,420000,3);assert(o.alarm_request);
  tick(&s,&x,&o,480000,1.2);tick(&s,&x,&o,540000,1.2);assert(o.level==AQ_CONTEXT_NOTICE&&!o.alarm_request);
  tick(&s,&x,&o,600000,.1);tick(&s,&x,&o,660000,.1);assert(o.level==AQ_CONTEXT_NONE);
  x.ae_ok=false;x.energy_score=3;tick(&s,&x,&o,720000,3);assert(o.using_fallback&&o.degraded);tick(&s,&x,&o,780000,3);tick(&s,&x,&o,840000,3);assert(o.level==AQ_CONTEXT_HIGH&&!o.alarm_request);
  x.ae_ok=true;tick(&s,&x,&o,900000,3);assert(!o.using_fallback&&o.level<AQ_CONTEXT_HIGH);
  assert(!aq_ai_levels_step(&s,&cfg,&x,900000,&o));assert(o.level<AQ_CONTEXT_HIGH);
  x.updated=false;assert(!aq_ai_levels_step(&s,&cfg,&x,1200000,&o));assert(!o.notice&&o.degraded);
  cfg.generation++;x.updated=true;x.source_ms=UINT64_C(1000000000000);assert(!aq_ai_levels_step(&s,&cfg,&x,1260000,&o));assert(!o.notice);tick(&s,&x,&o,1320000,1.5);assert(o.notice);
  cfg.ae_high=.5;assert(aq_ai_levels_step(&s,&cfg,&x,1320000,&o)==-1);cfg.ae_high=2;
  aq_score_calibration_t cal={0};float b[8]={0},scratch[8]={0};aq_calibration_proposal_t p;
  assert(aq_score_calibration_propose(&cal,b,scratch,8,6,.5,.75,.5,7,&p)==0&&!p.ready);
  assert(aq_score_calibration_observe(&cal,b,8,1,0,false,true,false)==0&&cal.count==0);
  assert(aq_score_calibration_observe(&cal,b,8,1,0,true,false,false)==0);assert(aq_score_calibration_observe(&cal,b,8,1,0,true,true,true)==0);assert(aq_score_calibration_observe(&cal,b,8,NAN,0,true,true,false)==0);
  for(int i=0;i<8;i++)assert(aq_score_calibration_observe(&cal,b,8,(float)(i+1),(uint64_t)i*60000,true,true,false)==1);
  assert(aq_score_calibration_observe(&cal,b,8,9,420000,true,true,false)==0&&cal.count==8);
  assert(aq_score_calibration_propose(&cal,b,scratch,8,6,.5,.75,.5,7,&p)==1);assert(p.ready&&!p.approved&&fabsf(p.notice-4.5f)<1e-6f&&fabsf(p.high-6.25f)<1e-6f);
  assert(aq_score_calibration_observe(&cal,b,8,9,480000,true,true,false)==1);assert(aq_score_calibration_observe(&cal,b,8,10,540000,true,true,false)==1);assert(aq_score_calibration_propose(&cal,b,scratch,8,6,.5,.75,.5,7,&p)==1);assert(fabsf(p.notice-6.5f)<1e-6f&&p.high==7&&!p.approved);
  assert(aq_score_calibration_propose(&cal,b,b,8,6,.5,.75,.5,7,&p)==-1);
  puts("{\"passed\":true,\"scope\":\"synthetic host functional tests, no real calibration days collected\"}");return 0;
}
