#include "aq_runtime.h"
#include "aq_infer.h"
#include "aq_ai_levels.h"
#include <cmath>
#include <string.h>
extern "C" int aq_ai_minute(const float ring[80][6],const aq_models_t *m,aq_ai_state_t *st,bool force_rca,aq_ai_result_t *r){
  if(!m||!st||!r)return -1;
  memset(r,0,sizeof(*r));r->cause_id=6;
  if(!ring||!std::isfinite(m->anomaly_threshold)||m->anomaly_threshold<=0||!std::isfinite(m->min_cause_confidence)||m->min_cause_confidence<0||m->min_cause_confidence>1){st->consecutive_hot=0;r->error_code=-1;return -1;}
  float x[60];int8_t q[60],y[60];
  if(!aq_features_ae(ring,x)){st->consecutive_hot=0;r->error_code=-10;return -10;}
  r->positive_energy=aq_positive_energy(x);r->energy_valid=std::isfinite(r->positive_energy);
  int e=aq_model_load(m->anomaly_model,m->anomaly_bytes);
  if(!e)e=aq_model_quantize_input(x,60,q);
  if(!e)e=aq_model_invoke(q,60,y,m->anomaly_output_dim);
  if(e){st->consecutive_hot=0;r->error_code=e;return e;}
  float scale=aq_model_output_scale();int zero=aq_model_output_zero();
  if(m->reconstruction){
    if(m->anomaly_output_dim!=60){r->error_code=-11;return -11;}
    double sum=0;for(int i=0;i<60;i++){double d=(y[i]-zero)*scale-x[i];sum+=d*d;}r->score=(float)(sum/60.);
  }else{
    if(m->anomaly_output_dim!=1){r->error_code=-12;return -12;}
    r->score=(y[0]-zero)*scale;
  }
  if(!std::isfinite(r->score)){r->error_code=-13;return -13;}
  r->score_ratio=r->score/m->anomaly_threshold;
  if(r->score>m->anomaly_threshold){if(st->consecutive_hot<65535)st->consecutive_hot++;}else st->consecutive_hot=0;
  r->is_anomaly=st->consecutive_hot>=3;r->model_ok=true;
  if(!aq_features_rca(ring,r->evidence)){r->error_code=-14;return -14;}
  if(!(force_rca||r->is_anomaly))return 0;
  if(!m->rca_mean||!m->rca_std){r->error_code=-15;return -15;}
  float norm[21];for(int i=0;i<21;i++){
    if(!std::isfinite(m->rca_mean[i])||!std::isfinite(m->rca_std[i])||m->rca_std[i]<=0){r->error_code=-16;return -16;}
    norm[i]=fmaxf(-8,fminf(8,(r->evidence[i]-m->rca_mean[i])/m->rca_std[i]));
  }
  e=aq_model_load(m->rca_model,m->rca_bytes);
  if(!e)e=aq_model_quantize_input(norm,21,q);
  if(!e)e=aq_model_invoke(q,21,y,7);
  if(e){r->error_code=e;return e;}
  scale=aq_model_output_scale();zero=aq_model_output_zero();float best=-1;int id=6;
  for(int i=0;i<7;i++)if(m->supported_cause_mask&(1u<<i)){float p=(y[i]-zero)*scale;if(p>best){best=p;id=i;}}
  r->confidence=fmaxf(0,fminf(1,best));if(best>=m->min_cause_confidence)r->cause_id=id;
  return 0;
}
