#include "aq_ai_levels.h"
#include <math.h>
#include <string.h>
float aq_positive_energy(const float x[60]){
  if(!x)return NAN;
  const float w[6]={.1f,.3f,.1f,.3f,.2f,0};double sum=0;
  for(int i=0;i<60;i++){if(!isfinite(x[i]))return NAN;double v=fmaxf(x[i],0.f);sum+=v*v*w[i%6];}
  return (float)(sum/10.);
}
void aq_ai_levels_reset(aq_ai_levels_state_t *s){if(s)memset(s,0,sizeof(*s));}
static bool valid(const aq_ai_levels_config_t *c){return c&&isfinite(c->ae_notice)&&isfinite(c->ae_high)&&isfinite(c->energy_notice)&&isfinite(c->energy_high)&&c->ae_notice>0&&c->ae_high>=c->ae_notice&&c->energy_notice>0&&c->energy_high>=c->energy_notice&&c->clear_ratio>0&&c->clear_ratio<1&&c->notice_on_samples&&c->high_on_samples&&c->clear_samples&&c->stale_ms&&c->gap_ms;}
int aq_ai_levels_step(aq_ai_levels_state_t *s,const aq_ai_levels_config_t *c,const aq_context_observation_t *x,uint64_t now,aq_ai_levels_result_t *o){
  if(!o)return -1;
  memset(o,0,sizeof(*o));o->degraded=true;
  if(!s||!valid(c))return -1;
  if(s->generation!=c->generation){aq_ai_levels_reset(s);s->generation=c->generation;}
  if(x&&x->updated&&x->source_ms<=now&&now-x->source_ms<=c->stale_ms&&(!s->have_source||x->source_ms>s->source_ms)){
    int source=x->ae_ok&&isfinite(x->ae_score)&&x->ae_score>=0?AQ_CONTEXT_SOURCE_AE:x->energy_ok&&isfinite(x->energy_score)&&x->energy_score>=0?AQ_CONTEXT_SOURCE_ENERGY:AQ_CONTEXT_SOURCE_NONE;
    bool gap=s->have_source&&x->source_ms-s->source_ms>c->gap_ms;
    if(gap||source!=s->source){s->notice_run=s->high_run=s->clear_run=s->high_clear_run=0;s->level=0;}
    s->have_source=true;s->source_ms=x->source_ms;s->source=source;
    if(!source){s->level=0;s->notice_run=s->high_run=s->clear_run=s->high_clear_run=0;s->last_ratio=0;}
    else{
      float score=source==AQ_CONTEXT_SOURCE_AE?x->ae_score:x->energy_score;
      float low=source==AQ_CONTEXT_SOURCE_AE?c->ae_notice:c->energy_notice;
      float high=source==AQ_CONTEXT_SOURCE_AE?c->ae_high:c->energy_high;
      s->last_ratio=score/high;
      s->notice_run=score>low?(s->notice_run<c->notice_on_samples?s->notice_run+1:s->notice_run):0;
      s->high_run=score>high?(s->high_run<c->high_on_samples?s->high_run+1:s->high_run):0;
      s->clear_run=score<low*c->clear_ratio?(s->clear_run<c->clear_samples?s->clear_run+1:s->clear_run):0;
      s->high_clear_run=score<high*c->clear_ratio?(s->high_clear_run<c->clear_samples?s->high_clear_run+1:s->high_clear_run):0;
      if(s->high_run>=c->high_on_samples)s->level=AQ_CONTEXT_HIGH;
      else if(s->notice_run>=c->notice_on_samples&&s->level<AQ_CONTEXT_NOTICE)s->level=AQ_CONTEXT_NOTICE;
      if(s->level==AQ_CONTEXT_HIGH&&s->high_clear_run>=c->clear_samples)s->level=AQ_CONTEXT_NOTICE;
      if(s->clear_run>=c->clear_samples)s->level=AQ_CONTEXT_NONE;
    }
  }
  bool fresh=s->have_source&&s->source_ms<=now&&now-s->source_ms<=c->stale_ms;
  if(!fresh){s->level=0;s->notice_run=s->high_run=s->clear_run=s->high_clear_run=0;}
  o->level=s->level;o->source=fresh?s->source:AQ_CONTEXT_SOURCE_NONE;o->notice=s->level>=AQ_CONTEXT_NOTICE;
  o->using_fallback=fresh&&s->source==AQ_CONTEXT_SOURCE_ENERGY;o->degraded=!fresh||s->source!=AQ_CONTEXT_SOURCE_AE;
  o->alarm_request=s->level==AQ_CONTEXT_HIGH&&c->alarm_profile_approved&&s->source==AQ_CONTEXT_SOURCE_AE;
  o->score_ratio=fresh?s->last_ratio:0;
  return 0;
}
