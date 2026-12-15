#include "aq_score_calibration.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>
void aq_score_calibration_reset(aq_score_calibration_t *s){if(s)memset(s,0,sizeof(*s));}
int aq_score_calibration_observe(aq_score_calibration_t *s,float *b,size_t cap,float score,uint64_t ms,bool approved,bool ok,bool high){
  if(!s||!b||!cap||s->next>=cap||s->count>cap)return -1;
  if(!approved||!ok||high||!isfinite(score)||score<0)return 0;
  if(s->have_source&&(ms<=s->last_source_ms||ms-s->last_source_ms<60000))return 0;
  b[s->next]=score;s->next=(s->next+1)%cap;if(s->count<cap)s->count++;
  s->last_source_ms=ms;s->have_source=true;s->total_eligible++;return 1;
}
static int cmp(const void*a,const void*b){float x=*(const float*)a,y=*(const float*)b;return (x>y)-(x<y);}
static float quant(const float*b,size_t n,float q){double p=(n-1)*(double)q;size_t i=(size_t)p;return i+1<n?(float)(b[i]+(p-i)*(b[i+1]-b[i])):b[n-1];}
int aq_score_calibration_propose(const aq_score_calibration_t *s,const float*b,float*scratch,size_t cap,size_t minimum,float qlo,float qhi,float lo,float hi,aq_calibration_proposal_t *o){
  if(!o)return -1;
  memset(o,0,sizeof(*o));
  if(!s||!b||!scratch||b==scratch||!cap||!minimum||minimum>cap||!isfinite(qlo)||!isfinite(qhi)||qlo<=0||qhi>=1||qhi<qlo||!isfinite(lo)||!isfinite(hi)||lo<=0||hi<lo||s->count>cap)return -1;
  o->samples=s->count;o->eligible_minutes=s->total_eligible;
  if(s->count<minimum)return 0;
  memcpy(scratch,b,s->count*sizeof(float));qsort(scratch,s->count,sizeof(float),cmp);
  o->notice=fmaxf(lo,fminf(hi,quant(scratch,s->count,qlo)));o->high=fmaxf(o->notice,fminf(hi,quant(scratch,s->count,qhi)));
  o->ready=true;o->approved=false;return 1;
}
